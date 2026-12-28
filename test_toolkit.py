import tempfile,unittest
import os
from unittest.mock import patch
from media import Path,ROOT,load,save,fingerprint,checkpoint,ProxyBatch,previous_scans
from review import reconcile,windows,groups,approve,validate,revision,timeline
from render import render
from vlm import request,verify,retry_marker,focus_candidate
from backends import local_config,model_files

def event(t,person='Alice',score='4-2',mine=True):
    return dict(time=t,seen=t+.5,pov=person,killer=person,mine=mine,score=score)

def count(*events,views=()):
    return [len(g) for g in groups(dict(events=events,views=views))]

class Rules(unittest.TestCase):
    def test_backend_is_explicit(self):
        cfg=dict(backend='bundled',name='test',audio=True)
        gemma=local_config(cfg,'gemma')
        self.assertEqual(gemma['backend'],'gemma')
        self.assertFalse(gemma['audio'])
        self.assertNotEqual(model_files('gemma'),model_files('bundled'))
        self.assertEqual(local_config(gemma,'qwen')['backend'],'bundled')
        self.assertIs(local_config(cfg,None),cfg)
    def test_focus_selects_risk(self):
        base=dict(flags=[],confidence=.94,kills=3,events=[event(1),event(4),event(6)])
        self.assertFalse(focus_candidate(base))
        for changes in (dict(flags=['有重复名字']),dict(confidence=.80),dict(kills=5),
                        dict(events=[event(1),event(1.25)]),dict(model=dict(agrees=False))):
            self.assertTrue(focus_candidate(dict(base,**changes)))
    def test_single(self):
        self.assertEqual(count(event(1),event(3,mine=False)),[])
    def test_cross_round(self):
        self.assertEqual(count(event(1),event(2,score='5-2')),[])
    def test_cross_player(self):
        self.assertEqual(count(event(1),event(2,'Bob')),[])
        self.assertEqual(count(event(1),event(5),views=[(2,'Bob'),(4,'Alice')]),[])
    def test_full_round(self):
        self.assertEqual(count(event(1),event(109)),[])
        self.assertEqual(count(event(1),event(45),event(109)),[3])
        self.assertEqual(count(*(event(i) for i in range(5))),[5])
    def test_two_rounds_one_source(self):
        self.assertEqual(count(*(event(t,score='3-2' if t<5 else '4-2') for t in range(8))),[5,3])
    def test_no_round(self):
        self.assertEqual(count(*(event(i,score='') for i in range(9))),[])
    def test_loopback_only(self):
        with patch('vlm.http.client.HTTPConnection') as c:
            c.return_value.getresponse.return_value.status=302
            c.return_value.getresponse.return_value.read.return_value=b''
            with self.assertRaises(RuntimeError):request(8080,'/test',{})
            c.assert_called_once_with('127.0.0.1',8080,timeout=240)

    def test_marker_retry_cannot_change_evidence(self):
        row=dict(events=[event(4)])
        result=dict(verdict='uncertain',readings=[['Alice','IV']])
        for read in ('Bob','Alice'):
            review=dict(frames=5,result=result)
            with patch('evidence.zoom_name',return_value=b'crop'),patch('vlm.request') as local:
                local.return_value={'choices':[{'message':{'content':'{"name":"'+read+'"}'}}]}
                retry_marker(review,row,None,dict(port=1,hud={},name='test'))
                self.assertEqual(review['result']['verdict'],'matched' if read=='Alice' else 'uncertain')
                self.assertEqual(result['readings'],[['Alice','IV']])
                self.assertEqual(row['events'][0]['killer'],'Alice')

class AbilityTiming(unittest.TestCase):
    def detect(self,*kills,views=(),ability=None):
        import numpy as np
        # Use the real feed icon in a synthetic strip. All following strips are blank.
        mask=np.load(ROOT/'models'/'ability.npy',allow_pickle=False)
        h,w=mask.shape
        strip=np.zeros((h+2,w+10,3),np.uint8)
        marked=strip.copy()
        marked[1:1+h,5:5+w]=(mask.astype(np.uint8)+155)[:,:,None]
        events=[dict(e,row=0) for e in [ability or event(8.5),*kills]]
        with patch('review.cv.VideoCapture'),patch('review.frame_at',side_effect=[marked]+[strip]*len(kills)):
            return reconcile(dict(events=events,views=views),dict(proxy='test',rate=4),ROOT,
                             dict(feed=[0,0,w+10,h+2,h+2,1]))['events']

    def test_ultimate_is_not_a_kill(self):
        self.assertEqual(self.detect(),[])
        self.assertEqual(count(*self.detect(event(11),event(13))),[])

    def test_full_fight_and_correct_ace(self):
        hits=self.detect(*(event(t) for t in [11,13,20.5,23.25,33]))
        self.assertEqual(count(*hits),[5])
        self.assertEqual(hits[0]['time'],11)
        self.assertEqual(hits[0]['ability_time'],8.5)
        self.assertFalse(any('ability_time' in e for e in hits[1:]))
        row=dict(id='A',selected=True,score='4-2',player='Alice',source='demo',events=hits,
                 first=11,last=33,kills=len(hits),ace=True,limits=[0,65])
        cfg=load(ROOT/'config.json')
        for mode in ('every','multi'):
            for cut,start in [('smart',6),('continuous',5.5)]:
                segments=timeline([row],'clean',dict(cfg,mode=mode,cut=cut))['segments']
                self.assertEqual(segments[0]['start'],start)
                self.assertTrue(all(s['kills']==5 and s['ace'] for s in segments))

    def test_no_carry_across_gaps_rounds_or_spectator_changes(self):
        for kill in [event(15),event(11,'Bob'),event(11,score='5-2'),event(11,score='')]:
            self.assertNotIn('ability_time',self.detect(kill)[0])
        self.assertNotIn('ability_time',self.detect(event(11),views=[(9,'Bob'),(10,'Alice')])[0])
        self.assertNotIn('ability_time',self.detect(event(11),ability=event(8.5,mine=False))[-1])

    def test_mid_round_fight_and_boundary(self):
        kills=[event(3),*self.detect(event(11))]
        p=dict(pre=3,post=2.5)
        self.assertEqual(len(windows(dict(events=kills,limits=[0,20]),'smart',p)),1)
        self.assertEqual(windows(dict(events=kills[1:],limits=[7,20]),'smart',p)[0][0],7)

class Combat(unittest.TestCase):
    def row(self,*events):
        return dict(events=list(events),rate=4,limits=[0,35],first=events[0]['time'],
                    last=events[-1]['time'],ace=False)

    def test_sound_or_camera_alone_do_not_extend_a_kill(self):
        from combat import adaptive
        r=self.row(event(12))
        for cue in ([30,0,0,1],[30,0,0,0]):
            self.assertEqual(adaptive(r,[cue]*140),[[10.05,13.85]])

    def test_sustained_fire_extends_both_edges(self):
        from combat import adaptive
        r=self.row(event(12))
        frames=[[10,0,0,0]]*140
        frames[36:57]=[[10,1,0,1]]*21
        self.assertEqual(adaptive(r,frames),[[7.05,14.95]])
        self.assertEqual(r['timing'][0]['burst'],[9,14])

    def test_idle_gaps_and_clutch(self):
        from combat import adaptive
        r=self.row(event(6),event(15))
        frames=[[10,0,0,0]]*140
        self.assertEqual(len(adaptive(r,frames)),2)
        r['events'][1]['alive_before']=[1,3]
        self.assertEqual(len(adaptive(r,frames)),1)
        r['events'][1]['alive_before']=[2,2]
        self.assertEqual(len(adaptive(r,[[15,1,0,0]]*140)),1)

    def test_anchor_and_limits(self):
        from combat import adaptive
        r=self.row(dict(event(11),ability_time=8.5,ability_after=13))
        r['limits']=[6.25,14]
        self.assertEqual(adaptive(r,[[20,0,0,0]]*140),[[6.25,14]])
        self.assertEqual(r['first'],11)

    def test_rating_optional_hud(self):
        from combat import rating
        hits=[event(1),event(3),event(11)]
        base=rating(hits)
        self.assertEqual(base['fast_kills'],1)
        self.assertIsNone(base['min_hp'])
        hits[2].update(headshot=True,hp_before=15,alive_before=[1,2])
        info=rating(hits)
        self.assertEqual((info['headshots'],info['solo_vs'],info['min_hp']),(1,2,15))
        self.assertGreater(info['highlight'],base['highlight'])
        self.assertLessEqual(rating(hits*5)['highlight'],100)

    def test_audio_optional_and_cancel(self):
        from combat import sound,audio_peaks
        import numpy as np
        rec=dict(audio=['aac'],rate=4,duration=10,source='fake.mp4')
        self.assertEqual(sound(rec,[],[],1),'unavailable')
        with patch('combat.run',side_effect=RuntimeError()):
            self.assertEqual(sound(rec,[event(4)],[],0),'unavailable')
        with patch('combat.run',side_effect=InterruptedError()):
            with self.assertRaises(InterruptedError):sound(rec,[event(4)],[],0)
        raw=np.zeros(8000,dtype='<i2')
        raw[4000:4400]=12000
        self.assertEqual(audio_peaks(raw.tobytes(),4),[2])

    def test_two_pass_requires_same_name_and_pov(self):
        from detect import Tracker
        import numpy as np
        from unittest.mock import Mock
        cfg=load(ROOT/'config.json')
        cfg['input_mode']='replay'
        cfg['hud']['feed'][-1]=1
        ocr=Mock()
        ocr.recognize.return_value=('100',.99)
        im=np.random.default_rng(28).integers(0,255,(1080,1920,3),dtype=np.uint8)
        def replay(names,switched=False):
            tracker=Tracker(ocr,cfg,4)
            if switched:tracker.views=[(1.1,'Bob')]
            answers=[(('',0),'')]*4+[((k,.98),'Enemy') for k in names]
            with patch('detect.active',side_effect=[False]*4+[True]*8),patch('detect.banner',return_value=''), \
                 patch('detect.read_pov',return_value=('Alice',.99)),patch('detect.read_score',return_value='4-2'), \
                 patch('detect.read_line',side_effect=answers):
                for n in range(12):tracker.frame(im,n)
            return tracker
        ok=replay(['Alice']*3)
        self.assertEqual(len(ok.events),1)
        self.assertTrue(ok.events[0]['recovered'])
        self.assertEqual(ok.events[0]['time'],1)
        self.assertEqual(replay(['Alice','Bob','Bob']).events,[])
        self.assertEqual(replay(['Alice']*3,True).events,[])

    def test_round_end_lingering_requires_uninterrupted_match(self):
        import numpy as np
        from review import lingering_row
        rng=np.random.default_rng(7)
        feed=rng.integers(0,255,(34,600,3),dtype=np.uint8)
        a=dict(event(46),row=0,victim='Enemy')
        b=dict(event(47.5,score='5-2'),row=0,victim='Enemy')
        def check():
            return lingering_row(None,a,b,feed,feed,dict(rate=4),dict(feed=[0,0,600,34,34,2]),[])
        with patch('review.frame_at',return_value=feed):self.assertTrue(check())
        with patch('review.frame_at',return_value=np.zeros_like(feed)):self.assertFalse(check())
        b['victim']='Other'
        self.assertFalse(check())

    def test_only_simultaneous_rows_confirm_repeated_victim(self):
        from review import coalesce
        import numpy as np
        rec=dict(proxy='test',rate=4)
        hits=[dict(event(1),victim='B',row=0),dict(event(4),victim='B',row=1)]
        line=np.random.default_rng(4).integers(0,255,(34,600,3),dtype=np.uint8)
        hud=dict(feed=[0,0,600,34,34,2])
        for active,count_expected in (([False,True],1),([True,True],2)):
            with patch('review.cv.VideoCapture'),patch('review.frame_at',return_value=np.vstack([line,line])), \
                 patch('detect.Reader'),patch('detect.active',side_effect=active), \
                 patch('detect.read_line',return_value=(('Alice',.97),'B')):
                found=coalesce(hits,rec,ROOT,hud)
                self.assertEqual(len(found),count_expected)
                if len(found)==2:self.assertTrue(found[1]['repeat_confirmed'])

class Approval(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.work=Path(temp.name)
        self.cfg=load(ROOT/'config.json')
        self.src=self.work/'test.mp4'
        self.src.write_bytes(b'unit test marker')
        self.rows=[dict(id='KTEST',source=str(self.src),key=fingerprint(self.src),selected=False,first=4,
            last=20,duration=25,limits=[0,25],events=[event(4),event(20)],flags=[],score='4-2',player='Alice',
            kills=2,ace=False,eligible=True,confidence=.95,first_tc='4',last_tc='20',thumbnail='',evidence='')]
        save(self.work/'candidates.json',self.rows)
    def test_montage_music_protects_kills(self):
        from montage import compose
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',cut='continuous',effect='auto',level=25)
        r=self.rows[0]
        r['events'][0]['ability_time']=3
        shot=compose([r],opts,self.cfg,[(19.8,.9)])['segments'][0]
        self.assertAlmostEqual(shot['impact'],19.8)
        self.assertLessEqual(shot['start'],2.55)
        self.assertGreaterEqual(shot['end'],20.5)
        self.assertNotIn('accent',compose([r],opts,self.cfg,[(22,.9)])['segments'][0])
        with self.assertRaises(ValueError):compose([r],dict(opts,mode='multi'),self.cfg,[])
        with self.assertRaises(ValueError):compose([r],dict(opts,ids=['KTEST']*2),self.cfg,[])

    def test_montage_draft_gate_and_transition(self):
        from montage import compose,montage
        opts=dict(ids=['KOTHER','KTEST'],mode='every',style='clean',quality='compact',cut='continuous',effect='dip',level=25)
        a=self.rows[0]
        b=dict(a,id='KOTHER',limits=[0,20.6])
        plan=compose([a,b],opts,self.cfg,[])
        self.assertEqual([s['id'] for s in plan['segments']],opts['ids'])
        self.assertEqual(plan['segments'][0]['fx_out'],'cut')
        self.assertEqual(plan['segments'][1]['fx_in'],'cut')
        save(self.work/'candidates.json',[a,b])
        save(self.work/'montage.request.json',opts)
        with self.assertRaises(ValueError):montage(self.work,self.cfg,self.work/'missing.mp4')
        preview=self.work/'montage.preview.mp4'
        preview.write_bytes(b'preview')
        save(self.work/'montage.timeline.json',dict(plan,preview_key=fingerprint(preview)))
        with patch('montage.produce') as encode:
            montage(self.work,self.cfg)
            encode.assert_not_called()
        save(self.work/'montage.request.json',dict(opts,level=12))
        with self.assertRaises(ValueError):montage(self.work,self.cfg,self.work/'stale.mp4')
        b.update(flags=['疑似重复 KTEST'])
        with self.assertRaises(ValueError):compose([a,b],opts,self.cfg,[])

    def test_montage_clicks_and_silence(self):
        from montage import accents
        import numpy as np
        samples=np.zeros(24000,dtype='<f4')
        with patch('montage.run',return_value=samples.tobytes()):
            self.assertEqual(accents(self.src,2),([],2))
        for i in (3000,9000,15000,21000):samples[i:i+20]=.8
        with patch('montage.run',return_value=samples.tobytes()):
            hits,duration=accents(self.src,2)
            self.assertEqual(len(hits),4)
            for (t,_),expected in zip(hits,(.25,.75,1.25,1.75)):
                self.assertLess(abs(t-expected),.021)

    def test_narrow_local_border(self):
        from detect import personal_mark
        import numpy as np
        line=np.zeros((34,600,3),np.uint8)
        gold=(120,240,245)
        line[:,200]=gold
        line[:2,200:260]=gold
        line[-2:,200:260]=gold
        self.assertFalse(personal_mark(line))
        line[:,265:355]=(160,180,80)
        self.assertTrue(personal_mark(line))
        line[-3:]=0
        self.assertFalse(personal_mark(line))
        line[:,550:556]=gold
        self.assertFalse(personal_mark(line))

    def test_edit_removes_only_requested_kill(self):
        from montage import compose
        opts=dict(ids=['KTEST'],mode='multi',style='clean',quality='standard',cut='continuous',
                  effect='auto',level=25,omit={'KTEST':[1]})
        row=dict(self.rows[0],events=[event(t) for t in (4,8,12,16,20)],kills=5,ace=True)
        plan=compose([row],opts,self.cfg,[])
        a,b=plan['segments']
        self.assertEqual(a['indices'],[0])
        self.assertEqual(b['indices'],[2,3,4])
        self.assertTrue(a['end']<8<b['start'])
        self.assertFalse(b['ace'])
        self.assertEqual(b['kills'],4)
        self.assertEqual(len(row['events']),5)
        self.assertEqual(row['kills'],5)
        self.assertTrue(row['ace'])
        with self.assertRaises(ValueError):
            compose([row],dict(opts,omit={'KTEST':[1,2,3]}),self.cfg,[])
        with self.assertRaises(ValueError):
            compose([row],dict(opts,omit={'KTEST':[16]}),self.cfg,[])

    def test_trim_guards_and_manual_priority(self):
        from montage import compose
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',cut='continuous',
                  effect='auto',level=25,bounds={'KTEST-0':[1.5,21]})
        plan=compose(self.rows,opts,self.cfg,[(18.7,.9)])
        self.assertEqual(plan['segments'][0]['start'],1.5)
        self.assertNotIn('accent',plan['segments'][0])
        for pair in ([4.2,21],[0,20.1],[0,27],[-1,22]):
            with self.assertRaises(ValueError):
                compose(self.rows,dict(opts,bounds={'KTEST-0':pair}),self.cfg,[])
        r=dict(self.rows[0],events=[event(4),event(4.25)],last=4.25)
        with self.assertRaises(ValueError):
            compose([r],dict(opts,omit={'KTEST':[0]},bounds={}),self.cfg,[])

    def test_director_brief_and_guards(self):
        from director import rules,clean
        a=rules('一分钟左右，爆头和三杀以上，最精彩的 ACE 放最后，节奏快一点')
        self.assertEqual((a['seconds'],a['minimum'],a['pace']),(60,3,'fast'))
        self.assertTrue(a['union'] and a['ace_last'] and a['headshot'])
        b=rules('把今天所有录像里的狙击枪击杀剪出来，保留开枪之前的瞄准过程。')
        self.assertTrue(b['aim'] and b['sniper'] and b['today'])
        self.assertTrue(rules("Today's sniper kills, keep the aim")['today'])
        self.assertEqual(rules("三十秒，仅三杀以上，完整交火")['seconds'],30)
        self.assertEqual(rules("45 seconds, 3 kills or more, fast")['pace'],'fast')
        for bad in (dict(ids=['KTEST']),dict(minimum=0),dict(seconds=-1),dict(aim='true'),dict(pace='bogus')):
            with self.assertRaises(ValueError):clean(bad)
        with self.assertRaises(ValueError):rules('不要爆头')
        with self.assertRaises(ValueError):rules('')

    def test_director_scope_and_pinning(self):
        from director import propose,rules
        opts=dict(ids=['KTEST','KACE','KACE2'],mode='every',style='clean',quality='standard',cut='continuous',effect='auto',level=25)
        ace=dict(self.rows[0],id='KACE',kills=5,ace=True,events=[event(t) for t in (4,8,12,16,20)],highlight=96)
        rows=self.rows+[ace,dict(ace,id='KACE2',highlight=100)]
        result=propose(rows,opts,self.cfg,rules('三杀以上，最好的 ACE 放最后，60秒'))
        self.assertEqual(result['options']['ids'],['KACE','KACE2'])
        self.assertEqual(result['pinned'],'KACE2')
        self.assertEqual(result['kills'],10)
        result=propose(rows,opts,self.cfg,rules('三杀以上，最好的 ACE 放最后，15秒'))
        self.assertEqual(result['options']['ids'],['KACE2'])
        self.assertFalse((self.work/'approved.json').exists())

    def test_director_filtered_evidence(self):
        from director import propose,rules
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',cut='continuous',effect='cut',level=25)
        self.rows[0]['events'][0]['headshot']=True
        out=propose(self.rows,opts,self.cfg,rules('只要爆头'))
        self.assertEqual(out['options']['omit']['KTEST'],[1])
        self.assertEqual(out['kills'],1)
        with self.assertRaises(ValueError):propose(self.rows,opts,self.cfg,rules('狙击枪击杀'))
        sniper=propose(self.rows,opts,self.cfg,rules('狙击枪，保留瞄准'),{('KTEST',1)})
        self.assertEqual(sniper['options']['omit']['KTEST'],[0])
        self.assertEqual(sniper['options']['bounds']['KTEST-1'][0],15)
        with self.assertRaises(ValueError):propose(self.rows,dict(opts,mode='multi'),self.cfg,rules('只要爆头'))
        self.assertEqual(len(self.rows[0]['events']),2)

    def test_director_rules_offline(self):
        from director import direct
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',cut='continuous',effect='auto',level=25)
        save(self.work/'director.request.json',dict(options=opts,prompt='保留完整交火'))
        with patch('director.engine') as start:
            direct(self.work,self.cfg,'rules')
            start.assert_not_called()
        self.assertFalse((self.work/'montage.request.json').exists())
        self.assertTrue((self.work/'director.proposal.json').exists())
        self.assertFalse((self.work/'approved.json').exists())

    def test_worker_cap(self):
        from media import worker_cap
        self.assertEqual(worker_cap(3,12,12000,8000),3)
        self.assertEqual(worker_cap(3,12,2000,8000),1)
        self.assertEqual(worker_cap(3,12,8000,1300),1)
        self.assertEqual(worker_cap(3,12,12000,None),2)
        self.assertEqual(worker_cap(1,12,12000,8000),1)

    def test_speed_map_protects_hold_and_shooting(self):
        import numpy as np
        from rhythm import movement_runs, mapping, offset, resample_peaks
        still=[[2,0,0,0]]*40
        self.assertEqual(movement_runs(still,4,0,10),[])
        move=[[17,0,0,0]]*40
        move[15]=[20,1,0,1]
        move[23]=[22,0,1,0]
        runs=movement_runs(move,4,0,10)
        self.assertTrue(runs)
        self.assertTrue(all(not (lo<=fire<=hi) for lo,hi,_ in runs for fire in (15/4,23/4)))
        curve=mapping(1,9,[(2,5,1.5),(6,6.7,.7)])
        self.assertAlmostEqual(offset(curve,6.7),5.)
        self.assertTrue(all(x[3]==y[2] for x,y in zip(curve,curve[1:])))
        peaks=np.zeros(320);peaks[218]=210
        wave=resample_peaks(peaks,dict(map=curve,frames=438),60,1)
        self.assertLessEqual(abs(np.argmax(wave)-40*offset(curve,6.45)),1)

    def test_motion_decisions(self):
        import cv2 as cv
        import numpy as np
        from rhythm import shot_motion,transition
        img=np.random.default_rng(9).integers(0,255,(160,320),dtype=np.uint8)
        h=shot_motion(img,np.roll(img,6,axis=1))
        v=shot_motion(img,np.roll(img,-7,axis=0))
        self.assertGreater(h[2],.32)
        self.assertAlmostEqual(h[0],6,delta=.25)
        self.assertEqual(transition(h,h),'sweep_h')
        self.assertEqual(transition(v,v),'sweep_v')
        self.assertEqual(transition(h,[-6,0,1]),'dip')
        self.assertEqual(transition(h,v),'dip')
        self.assertEqual(transition([0,0,0],[0,0,0]),'cut')

    def test_impact_align_and_manual_trim(self):
        from montage import compose
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',cut='continuous',
                  effect='motion',level=25,speed='finish')
        shot=compose(self.rows,opts,self.cfg,[(19.4,.9)])['segments'][0]
        self.assertAlmostEqual(shot['impact'],19.4,places=5)
        self.assertAlmostEqual(shot['markers'][-1],19.4,places=5)
        self.assertEqual([x[-1] for x in shot['map']],[1.,.7,1.])
        fixed=dict(opts,bounds={'KTEST-0':[1.4,21.4]})
        shot=compose(self.rows,fixed,self.cfg,[(19.0,.9)])['segments'][0]
        self.assertEqual(shot['start'],1.4)
        self.assertNotIn('accent',shot)
        with self.assertRaises(ValueError):compose(self.rows,dict(opts,speed='999'),self.cfg,[])

    def test_music_window(self):
        import numpy as np
        from rhythm import music_cue,sections,energy_profile
        x=np.full(12000*50,.01,dtype=np.float32)
        x[12000*26:12000*32]=.75
        energy=energy_profile(x,[])
        plan=dict(duration=15,segments=[dict(id='KTEST',impact=11,ace=False,kills=2)])
        cue=music_cue(energy,50,plan,self.rows)
        self.assertTrue(26<=cue+11<=32)
        self.assertEqual(music_cue(energy,14,plan,self.rows),0)
        self.assertEqual(music_cue([40]*200,50,plan,self.rows),0)
        self.assertTrue({'lift','peak'}.issubset({e['kind'] for e in sections(energy)}))
        self.assertFalse(sections([0]*40))

    def test_clear_only_verified_preview_cache(self):
        from montage import clear_preview_cache
        cache=self.work/'preview-cache'
        cache.mkdir()
        user=cache/'my.mov'
        user.write_bytes(b'user')
        test=cache/('b'*64+'.mov')
        test.write_bytes(b'unchanged')
        marker=test.with_suffix('.json')
        save(marker,fingerprint(test))
        other=cache/('c'*64+'.mov')
        other.write_bytes(b'changed')
        save(other.with_suffix('.json'),'wrong')
        clear_preview_cache(self.work)
        self.assertFalse(test.exists() or marker.exists())
        self.assertTrue(user.exists() and other.exists())

    def test_recurring_sections(self):
        import numpy as np
        from rhythm import recurring_sections,energy_profile,sections
        rng=np.random.default_rng(3)
        a=rng.normal(0,.02,12000*62).astype('float32')
        h=rng.normal(0,.4,6000*16).astype('float32')
        for k in range(0,16,2):
            h[k*6000:(k+1)*6000]=np.convolve(h[k*6000:(k+1)*6000],np.ones(9)/9,'same')
        a[12000*14:12000*22]=h
        a[12000*42:12000*50]=h
        hooks=[s['at'] for s in recurring_sections(a,energy_profile(a,[])) if s['kind']=='hook']
        self.assertEqual(len(hooks),2)
        self.assertAlmostEqual(hooks[1]-hooks[0],28,delta=.5)
        labels=sections([45]*120,recurring_sections(a,energy_profile(a,[])),30)
        self.assertEqual([s['at'] for s in labels if s['kind']=='hook'],[hooks[1]-30])
        a.fill(0)
        self.assertEqual(recurring_sections(a,energy_profile(a,[])),[])

    def template(self):
        return dict(version=1,seconds=40.,shots=15,hold=1.7,median=1.2,thirds=[3,2,1],
                    flash=2,blur=3,attack=48.,light=35.,saturation=28.,mono=1.,
                    coverage=0.,slow=None,fast=None)

    def test_reference_schema_blocks_media_and_nonfinite_values(self):
        from reference import verify_template
        t=self.template()
        self.assertEqual(verify_template(t),t)
        for extra in (dict(path='video.mp4'),dict(music='x'),dict(version=True),dict(thirds=[1,2]),
                      dict(median=float('nan')),dict(blur=-1),dict(attack='42'),dict(hold=100),
                      dict(coverage=0.,slow=3.,fast=5.),dict(shots=2),dict(light=False)):
            with self.assertRaises(ValueError):verify_template(dict(t,**extra))

    def test_reference_import_offline(self):
        from reference import reference
        t=self.template()
        name=self.work/'import.json'
        save(name,t)
        with patch('reference.run',side_effect=AssertionError):
            reference(self.work,None,[],name)
            self.assertEqual(load(self.work/'reference.style.json'),t)
            name.write_bytes(b' '*5000)
            with self.assertRaises(ValueError):reference(self.work,None,[],name)
        self.assertFalse((self.work/'approved.json').exists())

    def test_reference_clock_and_competing_sources(self):
        import numpy as np
        from reference import match
        raw=np.random.default_rng(7).normal(size=(91,128)).astype('float32')
        raw/=raw.std(axis=1,keepdims=True)
        for ref,code in ((raw,'normal'),(raw[::2],'fast'),(np.repeat(raw,2,axis=0),'slow')):
            rows=match(ref,[raw])
            self.assertGreater(len(rows),len(ref)*.6)
            self.assertEqual(set(r['kind'] for r in rows),{code})
        self.assertEqual(match(raw,[raw,raw]),[])
        self.assertEqual(match(np.repeat(raw[1:2],40,axis=0),[raw]),[])

    def test_source_jump_and_visual_flash(self):
        from reference import refine
        points=[dict(at=t,source=0,time=s,rate=1.) for t,s in [(1,4),(1.1,4.1),(2.1,12)]]
        changes=refine([dict(at=1,kind='blur')],points,5.)
        self.assertEqual(changes,[dict(at=1.6,kind='cut',matched=True)])

    def test_reference_handles_protect_manual_edits_and_evidence(self):
        from montage import compose
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',
                  cut='continuous',effect='cut',level=25,reference=self.template())
        r=self.rows[0]
        a=compose([r],opts,self.cfg,[])['segments'][0]
        self.assertGreater(a['start'],1)
        self.assertLess(a['end'],22.5)
        r['timing']=[dict(burst=[1.4,5.4]),dict(burst=[19,22])]
        b=compose([r],opts,self.cfg,[])['segments'][0]
        self.assertEqual((b['start'],b['end']),(1.,22.5))
        opts['bounds']={b['token']:[.8,22.9]}
        c=compose([r],opts,self.cfg,[(20,.9)])['segments'][0]
        self.assertEqual((c['start'],c['end']),(.8,22.9))
        self.assertEqual(c['marks'],[4,20])

    def test_reference_silent_video_and_outro(self):
        import numpy as np
        from reference import metrics,verify_template
        seq=np.random.default_rng(4).integers(0,200,(60,72,128,3),dtype=np.uint8)
        seq[38:]=seq[37]
        with patch('reference.frames',return_value=seq):
            report=metrics(self.src,dict(duration=6,audio=[]))[0]
        t=verify_template(report['template'])
        self.assertGreaterEqual(t['hold'],2.)
        self.assertIsNone(t['attack'])
        self.assertIsNone(t['slow'])
        self.assertNotIn('source',t)

    def test_reference_cache_uses_fingerprints(self):
        from reference import analyze
        from media import save
        cache=self.work/'reference.report.json'
        save(cache,dict(engine=1,inputs=[fingerprint(self.src)],template=self.template()))
        self.assertEqual(analyze(self.work,self.src),self.template())
        self.src.write_bytes(b'new source')
        with patch('reference.probe',side_effect=ValueError):
            with self.assertRaises(ValueError):analyze(self.work,self.src)
        with self.assertRaises(ValueError):analyze(self.work,self.src,[self.src])

    def test_recipe_schema_and_portability(self):
        from reference import verify_recipe,verify_template,split_elements
        t=split_elements(self.template())
        self.assertEqual(t['version'],2)
        self.assertEqual(verify_recipe(t),verify_template(t))
        self.assertEqual(split_elements(t),t)
        self.assertEqual(t['speed'],-1)
        self.assertEqual(t['mix'],3)
        for wrong in (dict(origins=[1]*9),dict(pins=1024),dict(pins=True),dict(beat=9),
                      dict(heads=[1,2,3.1]),dict(tails=[0,0,float('inf')]),dict(path='secret'),
                      dict(effect=-2),dict(speed=3),dict(mix=1.2),dict(version=1)):
            with self.assertRaises(ValueError):verify_recipe(dict(t,**wrong))

    def test_recipe_all_sources(self):
        from reference import split_elements,verify_recipe
        data=load(ROOT/'palette.json')
        self.assertEqual(list(data),list('ABCDEFGH'))
        for t in data.values():
            self.assertEqual(verify_recipe(t),split_elements(t))

    def test_recipe_library_skips_bad_metadata(self):
        from reference import style_library
        folder=self.work/'styles'
        folder.mkdir()
        save(folder/'valid.json',self.template())
        save(folder/'bad.json',dict(self.template(),file='secret'))
        with patch('media.data_root',return_value=self.work):
            style_library(self.work)
            data=load(self.work/'style-library.json')
            self.assertEqual((len(data['items']),data['skipped']),(9,1))
            with self.assertRaises(ValueError):style_library(self.work,[folder/'bad.json'])

    def test_recipe_preserves_manual_settings(self):
        from reference import split_elements,with_recipe
        opts=dict(ids=['KTEST'],speed='finish',effect='blur',mix='plain',bounds={'KTEST-0':[2.,22.]})
        t=split_elements(self.template())
        saved=with_recipe(opts,t)
        self.assertEqual(saved['speed'],'finish')
        self.assertEqual(saved['mix'],'both')
        self.assertEqual(saved['effect'],'motion')
        self.assertEqual(opts['effect'],'blur')
        self.assertEqual(saved['bounds'],opts['bounds'])

    def test_recipe_handles_and_beat_window(self):
        from montage import compose
        from reference import split_elements
        t=dict(split_elements(self.template()),heads=[1.5,2.,2.5],tails=[1.5,2.,1.25],beat=0)
        opts=dict(ids=['KTEST'],mode='every',style='clean',quality='standard',
                  cut='continuous',effect='cut',level=25,recipe=t)
        def shot():return compose(self.rows,opts,self.cfg,[(17.8,.9)])['segments'][0]
        s=shot()
        self.assertEqual((s['start'],s['end']),(2.5,21.25))
        self.assertNotIn('accent',s)
        t['beat']=1
        self.assertNotIn('accent',shot())
        t['beat']=2
        self.assertAlmostEqual(shot()['impact'],17.8)
        opts['bounds']={'KTEST-0':[1.,22.]}
        self.assertEqual((shot()['start'],shot()['end']),(1.,22.))
        opts['reference']=self.template()
        with self.assertRaises(ValueError):shot()

    def test_recipe_independent_thirds(self):
        from montage import compose
        from reference import split_elements
        rows=[dict(self.rows[0],id='R'+str(i)) for i in range(3)]
        opts=dict(ids=[r['id'] for r in rows],mode='every',style='clean',quality='standard',
                  cut='continuous',effect='cut',level=25)
        t=dict(split_elements(self.template()),heads=[1.5,0.,2.5],tails=[2.,1.,0.])
        plan=compose(rows,dict(opts,recipe=t),self.cfg,[])
        self.assertEqual([(s['start'],s['end']) for s in plan['segments']],[(2.5,22.),(1.,21.),(1.5,22.5)])
        self.assertEqual([s['marks'] for s in plan['segments']],[[4,20]]*3)

    def director_turn(self,prompt,prior=None,backend='rules',**options):
        from conversation import turn
        pool=['KTEST','KOTHER','KLAST','KSPARE']
        save(self.work/'candidates.json',[dict(self.rows[0],id=k) for k in pool])
        base=dict(ids=pool[:3],pool=pool,mode='every',style='clean',quality='standard',
                  cut='continuous',effect='cut',level=25,speed='normal',bounds={},omit={},music='')
        req=prior or dict(options=base)
        return turn(self.work,self.cfg,backend,dict(prompt=prompt,context=req.get('context'),
                                                  options=dict(req['options'],**options)))
    def test_director_branch_follows_kill_not_position(self):
        v1=self.director_turn('第二段第一杀慢放')
        v2=self.director_turn('再慢一点',v1)
        self.assertEqual(v2['options']['rates'],{'KOTHER-0':.5})
        self.assertGreater(v2['seconds'],v1['seconds'])
        v3=self.director_turn('它和第1段互换',v1)
        self.assertEqual(v3['options']['ids'][0],'KOTHER')
        self.assertEqual(v3['context']['focus'],'KOTHER')
        self.assertEqual(v1['options']['rates'],{'KOTHER-0':.7})
        self.assertEqual(v1['options']['ids'][0],'KTEST')
        self.assertFalse((self.work/'montage.request.json').exists())
        self.assertFalse((self.work/'approved.json').exists())
    def test_director_relative_clip_ordinals(self):
        v=self.director_turn('把收官那组放到最前面')
        self.assertEqual(v['options']['ids'],['KLAST','KTEST','KOTHER'])
        v=self.director_turn('下一段慢放',v)
        self.assertEqual(v['options']['rates'],{'KTEST-1':.7})
        v=self.director_turn('上一段和最后一段互换',v)
        self.assertEqual(v['options']['ids'],['KOTHER','KTEST','KLAST'])
        with self.assertRaises(ValueError):self.director_turn('上一段慢放')
    def test_director_checked_pool_and_multi_limits(self):
        v=self.director_turn('Replace clip 2 with candidate 4')
        self.assertEqual(v['options']['ids'][1],'KSPARE')
        for prompt in ('第2段换成候选5','第2段换成候选1','第3段第3杀慢放','第7回合慢放'):
            with self.assertRaises(ValueError):self.director_turn(prompt)
        with self.assertRaises(ValueError):self.director_turn('第二段慢放',mode='multi')
    def test_director_locks_and_partial_failure(self):
        v=self.director_turn('中间快一点')
        v['options']['recipe']['pins']=1<<7
        with self.assertRaises(ValueError):self.director_turn('第1段放最后，再慢一点',v)
        self.assertEqual(v['options']['ids'][0],'KTEST')
        self.assertNotIn('rates',v['options'])
    def test_director_does_not_trust_model_ordinals(self):
        with patch('director.engine'),patch('director.local_config'),patch('director.ask',return_value={'command':'第2段慢放'}):
            with self.assertRaises(ValueError):self.director_turn('给收尾来点电影感',backend='qwen')
    def test_director_local_transition_and_omissions(self):
        v=self.director_turn('第2段转场改成淡黑',omit={'KTEST':[0]})
        self.assertEqual(v['kills'],5)
        self.assertEqual(list(v['options']['joins'].values()),['dip'])
        v=self.director_turn('第1段第1杀慢放',v)
        self.assertEqual(v['options']['rates'],{'KTEST-1':.7})
        self.assertEqual(v['options']['omit'],{'KTEST':[0]})
    def test_no_automatic_render(self):
        with self.assertRaises(ValueError):render(self.work,self.work/'out.mp4',self.cfg)
    def test_batch_restores_original_order(self):
        bigger=self.work/'second.mp4'
        bigger.write_bytes(b'larger original with different duration')
        batch=ProxyBatch([self.src,bigger],self.work,4,3)
        def fake(i,path,*args):
            return dict(source=str(path)),1
        with patch('media._prepare_one',side_effect=fake):
            data=[Path(r['source']).stem for r in batch]
        records,data=batch.ordered(data)
        self.assertEqual(data,['test','second'])
        self.assertEqual(records,load(self.work/'media.json'))
    def test_previous_scan_requires_same_file_and_rate(self):
        prior=self.work/'projects'/'first'
        work=prior.parent/'second'
        (prior/'proxy').mkdir(parents=True)
        key=fingerprint(self.src)
        proxy=prior/'proxy'/(key+'-4.mp4')
        proxy.write_bytes(b'proxy-test')
        save(prior/'media.json',[dict(key=key,rate=4,proxy=proxy.name)])
        save(prior/'candidates.json',self.rows)
        with patch('media.ROOT',self.work):
            self.assertEqual(previous_scans(work,[self.src],4),{key:proxy})
            self.assertFalse(previous_scans(work,[self.src],6))
            self.assertFalse(previous_scans(self.work,[self.src],4))
            self.src.write_bytes(b'changed')
            self.assertFalse(previous_scans(work,[self.src],4))
    def test_verify_cache(self):
        cfg=dict(self.cfg['model'],hud=self.cfg['hud'])
        (self.work/'proxy').mkdir()
        proxy=self.work/'proxy/test.mp4'
        proxy.write_bytes(b'test')
        self.rows[0].update(proxy=proxy.name)
        save(self.work/'candidates.json',self.rows)
        rev=revision(self.rows)
        with patch('vlm.engine') as server,patch('vlm.classify') as classify,patch('vlm.model_files',return_value=(self.src,)):
            classify.side_effect=lambda r,w,c:dict(name=cfg['name'],result=dict(verdict='matched',kills=2))
            self.assertEqual(verify(self.work,cfg,None,focus=True)['skipped'],1)
            server.assert_not_called()
            self.assertEqual(verify(self.work,cfg,None)['processed'],1)
            self.assertEqual(verify(self.work,cfg,None)['cached'],1)
            self.assertEqual(server.call_count,1)
            proxy.write_bytes(b'changed')
            self.assertEqual(verify(self.work,cfg,None)['processed'],1)
            self.assertEqual(verify(self.work,cfg,None,force=True)['processed'],1)
            self.assertEqual(verify(self.work,dict(cfg,frames=9),None)['processed'],1)
            self.assertEqual(verify(self.work,local_config(cfg,'gemma'),None)['processed'],1)
            self.assertEqual(classify.call_count,5)
            self.assertEqual(revision(load(self.work/'candidates.json')),rev)
            self.assertFalse((self.work/'approved.json').exists())
    def test_cancel_marker(self):
        marker=self.work/'stop'
        with patch.dict(os.environ,POV_STUDIO_CANCEL=str(marker)):
            checkpoint()
            marker.touch()
            with self.assertRaises(InterruptedError):checkpoint()
            marker.unlink()
            checkpoint()
        self.assertFalse((self.work/'approved.json').exists())
    def test_flash_requires_explicit_ids(self):
        with patch('vlm.flash') as remote:
            with self.assertRaises(ValueError):verify(self.work,self.cfg['model'],None,True)
            with self.assertRaises(ValueError):verify(self.work,self.cfg['model'],['BAD'],True)
            with self.assertRaises(ValueError):verify(self.work,dict(backend='flash'),['KTEST'])
            remote.assert_not_called()
    def test_multi_blocks_double(self):
        with self.assertRaises(ValueError):approve(self.work,self.cfg,['KTEST'],'clean')
    def test_single_in_every(self):
        self.cfg['mode']='every'
        self.rows[0].update(kills=1,last=4,events=[event(4,score='')],score='')
        save(self.work/'candidates.json',self.rows)
        approve(self.work,self.cfg,['KTEST'],'clean')
        self.assertEqual(load(self.work/'timeline.json')['segments'][0]['kills'],1)
    def test_preserve_each_kill(self):
        r=self.rows[0]
        r.update(selected=True,kills=3,events=[event(4),event(7),event(20)])
        for key,whf in [('compact',(1920,1080,30)),('standard',(1920,1080,60)),('high',(2560,1440,60))]:
            plan=timeline([r],'clean',dict(self.cfg,quality=key))
            self.assertEqual(tuple(plan['settings'][k] for k in ('width','height','fps')),whf)
            self.assertEqual(len(plan['segments']),2)
            validate([r],plan,[r['id']])
            plan['segments'].pop()
            with self.assertRaises(ValueError):validate([r],plan,[r['id']])
    def test_stale_or_unknown(self):
        for ids,rev in [(['KTEST'],'stale'),(['BAD'],None),([],None),(['KTEST','KTEST'],None)]:
            with self.assertRaises(ValueError):approve(self.work,self.cfg,ids,'clean',rev)
    def test_guard(self):
        self.cfg.update(mode='every',cut='continuous')
        approve(self.work,self.cfg,['KTEST'],'clean',revision(self.rows))
        rows=load(self.work/'candidates.json')
        plan=load(self.work/'timeline.json')
        s=plan['segments'][0]
        self.assertEqual((s['start'],s['end']),(1,22.5))
        for field,v in [('start',5),('end',19),('kills',1),('source','other.mp4')]:
            with self.assertRaises(ValueError):validate(rows,dict(segments=[dict(s,**{field:v})]),['KTEST'])
        self.src.write_bytes(b'new')
        with self.assertRaises(ValueError):validate(rows,plan,['KTEST'])

if __name__=='__main__': unittest.main()
