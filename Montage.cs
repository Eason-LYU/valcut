using System;
using System.Windows.Input;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Microsoft.Win32;

partial class Studio {
 public class MixRequest {
  public Recipe recipe {get;set;}
  public ReferenceStyle reference {get;set;}
  public string[] ids {get;set;}
  public string[] pool {get;set;}
  public string mode {get;set;} public string quality {get;set;} public string style {get;set;}
  public string cut {get;set;} public string music {get;set;} public string effect {get;set;}
  public Dictionary<string,int[]> omit {get;set;} public Dictionary<string,double[]> bounds {get;set;}
  public string speed {get;set;} public string mix {get;set;}
  public int level {get;set;}
 }
 public class MixSettings {public int fps {get;set;}}
 public class MixSegment {
  public double start {get;set;} public double end {get;set;} public int frames {get;set;}
  public double min_end {get;set;} public double max_start {get;set;}
  public double left {get;set;} public double right {get;set;}
  public string token {get;set;} public int[] indices {get;set;}
  public double[][] map {get;set;} public double[] markers {get;set;}
  public double[] marks {get;set;} public int[] wave {get;set;}
  public string id {get;set;} public double at {get;set;} public double? accent {get;set;}
 }
 public class MusicSection {public double at {get;set;} public string kind {get;set;}}
 public class MixPlan {
  public int[] energy {get;set;} public double cue {get;set;} public MusicSection[] sections {get;set;}
  public double duration {get;set;} public double music_seconds {get;set;}
  public MixSettings settings {get;set;}
  public MixSegment[] segments {get;set;}
 }
 class MixShot {
  public string Title {get;set;} public string Detail {get;set;} public BitmapImage Image {get;set;}
  public Clip Clip {get;set;}
 }
 void ShowMontage(string testImage){
  try{
   var pool=rows.Where(r=>r.Pick&&r.eligible&&VisibleClip(r)).ToList();
   if(pool.Count==0){Status(Lang.T("请先勾选完整片段，再自动成片"));return;}
   Stop();SaveDraft();
   new MixWindow(this,pool,testImage);
  }catch(Exception e){if(testMode)throw;Error(e);}
 }

 partial class MixWindow {
  readonly Studio studio;
  readonly Window ui;
  readonly List<Clip> pool,order=new List<Clip>();
  readonly ListBox list;
  readonly MediaElement player;
  readonly Slider slider;
  readonly Canvas track;
  readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(70)};
  readonly string request,preview;
  readonly string[] effects={"auto","blur","dip","cut","motion"};
  readonly string[] speeds={"normal","finish","adaptive"};
  readonly string[] mixes={"plain","align","duck","both"};
  readonly int[] levels={12,25,45};
  readonly Stack<string> undo=new Stack<string>(),redo=new Stack<string>();
  Dictionary<string,int[]> omit=new Dictionary<string,int[]>();
  Dictionary<string,double[]> bounds=new Dictionary<string,double[]>();
  string music="",state;
  bool running,ready,playing,ticking,updating,full;
  MixPlan plan;
  T Get<T>(string id) where T:class{return (T)ui.FindName(id);}
  Button Btn(string id){return Get<Button>(id);}
  TextBlock Label(string id){return Get<TextBlock>(id);}
  ComboBox Box(string id){return Get<ComboBox>(id);}
  Clip Current {get{return list.SelectedIndex>=0&&list.SelectedIndex<order.Count?order[list.SelectedIndex]:order[0];}}
  void Message(string message){Label("message").Text=message;Label("message").ToolTip=message;}
  string FileIn(string name){return Path.Combine(studio.work,name);}
  MixRequest Options(){
   return new MixRequest{recipe=activeRecipe,reference=activeStyle,ids=order.Select(c=>c.id).ToArray(),pool=pool.Select(c=>c.id).ToArray(),
    mode=studio.Index("mode")==0?"multi":"every",style=studio.Index("style")==1?"vertical":"clean",
    quality=new[]{"compact","standard","high"}[studio.Index("quality")],effect=effects[Box("fx").SelectedIndex],
    level=levels[Box("level").SelectedIndex],cut=Box("pace").SelectedIndex==0?"continuous":"smart",music=music,
    speed=speeds[Box("speed").SelectedIndex],mix=mixes[Box("mix").SelectedIndex],omit=omit,bounds=bounds};
  }
  void Auto(IEnumerable<Clip> source){
   order.Clear();order.AddRange(source.OrderBy(c=>c.highlight??0).ThenBy(c=>c.kills).ThenBy(c=>c.headshots));
   if(order.Count>2){var first=order[order.Count-2];order.RemoveAt(order.Count-2);order.Insert(0,first);}
  }
  void Apply(string value){
   var saved=studio.json.Deserialize<MixRequest>(value);
   if(saved==null||saved.pool==null||!saved.pool.SequenceEqual(pool.Select(c=>c.id))||saved.ids==null||
      saved.ids.Length==0||saved.ids.Distinct().Count()!=saved.ids.Length||saved.ids.Except(saved.pool).Any())return;
   updating=true;
   try{
    order.Clear();order.AddRange(saved.ids.Select(id=>pool.First(c=>c.id==id)));
    activeRecipe=saved.recipe;activeStyle=saved.reference;music=saved.music??"";bounds=saved.bounds??new Dictionary<string,double[]>();
    omit=saved.omit??new Dictionary<string,int[]>();
    Box("speed").SelectedIndex=Math.Max(0,Array.IndexOf(speeds,saved.speed));
    Box("mix").SelectedIndex=Math.Max(0,Array.IndexOf(mixes,saved.mix));
    Box("level").SelectedIndex=Math.Max(0,Array.IndexOf(levels,saved.level));
    Box("fx").SelectedIndex=Math.Max(0,Array.IndexOf(effects,saved.effect));
    Box("pace").SelectedIndex=saved.cut=="smart"?1:0;
   }finally{updating=false;}
  }
  static double SourceAt(MixSegment s,double t){
   if(s.map!=null)foreach(var part in s.map)
    if(t<=part[3])return part[0]+Math.Max(0,t-part[2])*part[4];
   return Math.Min(s.end,s.start+t);
  }
  static double Delta(MixSegment s,double from,double to){
   if(s.map==null)return to-from;
   double dur=s.map.Last()[3];
   double a=Math.Max(0,Math.Min(dur,from)),b=Math.Max(0,Math.Min(dur,to));
   return SourceAt(s,b)-SourceAt(s,a)+(to-b)-(from-a);
  }
  void SmartEdit(){
   if(running||updating)return;
   // Reserve the most outstanding intact ACE or best surviving round for the end.
   Func<Clip,double> score=c=>(c.highlight??0)*Count(c)/(double)Math.Max(1,c.kills);
   var poolNow=order.ToList();
   var finale=poolNow.OrderByDescending(c=>Badge(c)=="ACE").ThenByDescending(score).First();
   poolNow.Remove(finale);order.Clear();
   if(poolNow.Count>0){
    var hook=poolNow.OrderByDescending(c=>score(c)+3*c.fast_kills-
     Math.Min(10,Math.Max(0,c.last-c.first)/4)).First();
    order.Add(hook);poolNow.Remove(hook);
    while(poolNow.Count>0){
     var prior=order.Last();
     var next=poolNow.OrderBy(c=>score(c)+(prior.source==c.source?7:0)+(prior.player==c.player?3:0)).First();
     order.Add(next);poolNow.Remove(next);
    }
   }
   order.Add(finale);
   updating=true;
   try{Box("speed").SelectedIndex=2;Box("fx").SelectedIndex=4;Box("mix").SelectedIndex=3;}
   finally{updating=false;}
   Change(0);
  }
  void CacheSize(){
   var dir=FileIn("preview-cache");
   try{
    long bytes=Directory.Exists(dir)?new DirectoryInfo(dir).EnumerateFiles("*.mov").Where(f=>f.Name.Length==68).Sum(f=>f.Length):0;
    Btn("cached").Content=Lang.T("缓存 ")+(bytes/1048576.0).ToString("0.#")+" MB";
    Btn("cached").IsEnabled=!running&&bytes>0;
   }catch(Exception){Btn("cached").IsEnabled=false;}
  }
  async void ClearCache(){
   if(running||MessageBox.Show(ui,Lang.T("清理分段预览缓存？保留原片、剪辑草稿与当前预览。"),"VALCUT",MessageBoxButton.OKCancel,MessageBoxImage.Question)!=MessageBoxResult.OK)return;
   running=true;studio.SetBusy(true);Enabled();
   try{
    await studio.Run(studio.work,"montage --clear-preview-cache");
    Message(Lang.T("已清理可重建的分段预览缓存"));
   }catch(Exception ex){Message(ex.Message);}
   finally{running=false;studio.SetBusy(false);Enabled();}
  }
  string MusicNote(){
   if(music=="")return Lang.T("可直接预览原声版。添加配乐后自动卡点。");
   if(plan==null)return Lang.T("只微调镜头入点，让末杀靠近音乐重音。");
   return String.Format(Lang.T("重音对齐 {0} / {1} 个镜头"),plan.segments.Count(s=>s.accent.HasValue),plan.segments.Length)
     +(plan.cue>0?"   ·   "+Lang.T("配乐入点 ")+plan.cue.ToString("0.##")+"s":"")
     +(plan.music_seconds+.05<plan.duration?Lang.T("   ·   配乐结束后保留原声"):"");
  }
  void Write(string value){
   if(testMode)return;
   File.WriteAllText(request+".tmp",value);
   if(File.Exists(request))File.Replace(request+".tmp",request,null);else File.Move(request+".tmp",request);
  }
  int[] Removed(Clip c){return omit.ContainsKey(c.id)?omit[c.id]:new int[0];}
  int Count(Clip c){return c.kills-Removed(c).Length;}
  string Badge(Clip c){return Count(c)==5&&c.kills==5?"ACE":Count(c)+"K";}
  void Refresh(int index){
   updating=true;
   try{
    list.ItemsSource=order.Select((c,i)=>new MixShot{
     Title=(i+1).ToString("00")+"   "+Badge(c)+"   "+c.player,
     Detail=c.score+"    "+Path.GetFileName(c.source),Image=studio.Picture(FileIn(c.thumbnail)),Clip=c}).ToList();
    list.SelectedIndex=Math.Max(0,Math.Min(order.Count-1,index));list.ScrollIntoView(list.SelectedItem);
    Label("count").Text=order.Count+" / "+pool.Count;
    Label("track").Text=music==""?Lang.T("游戏原声"):Path.GetFileName(music);
    Label("track").ToolTip=music;Box("mix").IsEnabled=Box("level").IsEnabled=music!="";
    Btn("combine").Content=Lang.T("自由组合")+(activeRecipe==null?"":"  ✓");
    Btn("reference").Content=Lang.T("参考风格")+(activeStyle==null?"":"  ·  "+activeStyle.median.ToString("0.##")+"s");
    Label("beats").Text=MusicNote();
    Label("summary").Text=String.Join("     ",order.GroupBy(Badge).OrderByDescending(g=>g.First().kills).Select(g=>g.Key+" × "+g.Count()))+
     (plan==null?"":"      /      "+studio.Time(plan.duration)+"   ·   "+plan.settings.fps+" fps");
    Inspect();Draw();Enabled();
   }finally{updating=false;}
  }
  void Inspect(){
   var c=Current;
   Get<Image>("poster").Source=studio.Picture(FileIn(c.thumbnail));
   Label("grade").Text=Badge(c)+"   ·   "+c.player;
   Label("detail").Text=c.RoundLabel+"  "+Lang.T("精彩度 ")+(c.highlight??0)+" / 100";
   Label("range").Text="";
   var panel=Get<WrapPanel>("kills");panel.Children.Clear();
   for(int i=0;i<c.events.Length;i++){
    int k=i;var e=c.events[i];bool missing=Removed(c).Contains(i);
    var b=new Button{Content=missing?"↶ "+(i+1):(i+1).ToString(),Padding=new Thickness(7,4,7,4),ToolTip=studio.Time(e.time)+"   "+e.victim,Foreground=missing?Brushes.Orange:Brushes.Aquamarine};
    b.Click+=(s,a)=>{if(missing)Toggle(c,k);else if(plan!=null){
     var shot=plan.segments.FirstOrDefault(z=>z.id==c.id&&z.indices.Contains(k));
     if(shot!=null)Seek(shot.at+(shot.markers==null?e.time-shot.start:shot.markers[Array.IndexOf(shot.indices,k)]));
    }};
    panel.Children.Add(b);
    if(!missing){
     var x=new Button{Content="×",Padding=new Thickness(4,4,4,4),Margin=new Thickness(0,0,5,4),ToolTip=Lang.T("移除这次击杀")};
     x.Click+=(s,a)=>Toggle(c,k);panel.Children.Add(x);
    }
   }
   if(plan!=null){
    var shot=plan.segments.FirstOrDefault(z=>z.id==c.id);
    if(shot!=null)Range(shot);
   }
  }
  void Range(MixSegment s){Label("range").Text=String.Format("{0:F2}s    →    {1:F2}s",s.start,s.end);}
  void Toggle(Clip c,int k){
   var skip=Removed(c).ToList();
   if(!skip.Remove(k))skip.Add(k);
   if(c.kills==skip.Count){Message(Lang.T("请保留至少一次击杀，或移出整个回合"));return;}
   if(Options().mode=="multi"&&c.kills-skip.Count<3){Message(Lang.T("多杀版每回合至少三杀，请切到逐杀再删减"));return;}
   omit[c.id]=skip.ToArray();
   foreach(var key in bounds.Keys.Where(x=>x.StartsWith(c.id+"-")).ToArray())bounds.Remove(key);
   Change(list.SelectedIndex);
  }
  void Enabled(){
   CacheSize();
   Btn("make").IsEnabled=!running;
   Btn("play").IsEnabled=Btn("save").IsEnabled=ready&&!running;
   slider.IsEnabled=plan!=null&&!running;
   foreach(string id in new[]{"up","down","restore","reset","controls","shots","settings","back","exportTab","extras","timeline"})
    Get<FrameworkElement>(id).IsEnabled=!running;
   Btn("prev").IsEnabled=Btn("next").IsEnabled=ready&&!running;
   Btn("drop").IsEnabled=!running&&order.Count>1;
   Btn("undo").IsEnabled=!running&&undo.Count>0;
   Btn("redo").IsEnabled=!running&&redo.Count>0;
   Btn("stopTask").Visibility=Get<ProgressBar>("progress").Visibility=running?Visibility.Visible:Visibility.Collapsed;
   Get<ProgressBar>("progress").IsIndeterminate=running;
   Get<Border>("hint").Visibility=ready?Visibility.Collapsed:Visibility.Visible;
   Get<Image>("poster").Visibility=ready?Visibility.Collapsed:Visibility.Visible;
  }
  void Release(){
   ++seekVersion;scrub.Stop();Play(false);player.Close();player.Source=null;ready=false;Get<Image>("still").Source=null;
  }
  async void Change(int index,int history=0){
   if(updating||running)return;
   SyncMixerOptions();
   var next=studio.json.Serialize(Options());
   if(next==state&&plan!=null){Refresh(index);return;}
   Release();running=true;Enabled();studio.SetBusy(true);
   Message(Lang.T("正在读取时间轴和原声波形…"));
   try{
    Write(next);
    await studio.Run(studio.work,"montage --layout");
    var fresh=studio.json.Deserialize<MixPlan>(File.ReadAllText(FileIn("montage.layout.json")));
    if(state!=null&&next!=state){
     if(history<0){redo.Push(state);undo.Pop();}
     else if(history>0){undo.Push(state);redo.Pop();}
     else{undo.Push(state);redo.Clear();}
    }
    state=next;plan=fresh;
    slider.Maximum=plan.duration;
    Refresh(index);Seek(plan.segments.First(z=>z.id==Current.id).at);
    Message(Lang.T("已自动保存，生成预览后可逐帧检查和导出"));
   }catch(Exception e){
    try{if(state!=null){Apply(state);Write(state);}Refresh(index);}
    catch(Exception err){Message(err.Message);return;}
    Message(e is OperationCanceledException?Lang.T("操作已停止，已完成的本地缓存仍然保留"):e.Message);
   }finally{running=false;studio.SetBusy(false);Enabled();}
  }
  void History(int sign){
   var stack=sign<0?undo:redo;
   if(running||stack.Count==0)return;
   Apply(stack.Peek());Change(list.SelectedIndex,sign);
  }
  void Move(int step){
   int i=list.SelectedIndex;
   if(i<0||i+step<0||i+step>=order.Count||step==0)return;
   var c=order[i];order.RemoveAt(i);order.Insert(i+step,c);
   if(testMode)Refresh(i+step);else Change(i+step);
  }
  void Play(bool value){
   playing=value;Btn("play").Content=Lang.T(value?"暂停":"播放");
   if(value){Get<Image>("still").Source=null;player.Play();}else if(player.Source!=null)player.Pause();
  }
  void Seek(double t){
   if(plan==null)return;
   t=Math.Max(0,Math.Min(plan.duration,t));
   ticking=true;slider.Value=t;ticking=false;
   if(ready){Get<Image>("still").Source=null;player.Position=TimeSpan.FromSeconds(t);}
   ++seekVersion;
   if(!ready&&!testMode){scrub.Stop();scrub.Start();}
   CursorAt(t);
  }
  void Clock(){
   if(!ready||!playing)return;
   ticking=true;slider.Value=player.Position.TotalSeconds;ticking=false;CursorAt(slider.Value);
  }
  async void Make(bool export){
   if(running)return;
   if(plan==null){Change(list.SelectedIndex);return;}
   if(export&&!ready){Make(false);return;}
   string dest=null;
   if(export){
    var d=new SaveFileDialog{InitialDirectory=Directory.Exists(studio.ExportRoot)?studio.ExportRoot:"",
     FileName="VALCUT-Mix-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".mp4",Filter="MP4|*.mp4"};
    if(d.ShowDialog(ui)!=true)return;
    if(File.Exists(d.FileName)){Message(Lang.T("为保护已有视频，请指定新文件名。"));return;}
    dest=d.FileName;
   }
   Play(false);
   if(!export)Release();
   running=true;Enabled();studio.SetBusy(true);
   try{
    Write(state);
    Message(Lang.T(export?"正在从原片导出…":"正在本机编排并生成预览…"));
    Label("prompt").Text=Label("message").Text;
    await studio.Run(studio.work,export?"montage --confirm-output "+studio.Q(dest):"montage");
    if(export){Message(Lang.T("成片已保存   ")+dest);studio.Status(Label("message").Text);return;}
    player.Source=new Uri(preview);player.Volume=1;ready=true;Seek(slider.Value);Play(true);
    Btn("combine").Content=Lang.T("自由组合")+(activeRecipe==null?"":"  ✓");
    Btn("reference").Content=Lang.T("参考风格")+(activeStyle==null?"":"  ·  "+activeStyle.median.ToString("0.##")+"s");
    Label("beats").Text=MusicNote();
    Message(Lang.T("点击左侧镜头跳转。确认后从原片导出。"));
   }catch(OperationCanceledException){Message(Lang.T("操作已停止，已完成的本地缓存仍然保留"));}
    catch(Exception e){Message(e.Message);}
    finally{running=false;studio.SetBusy(false);Enabled();Label("prompt").Text=Lang.T("生成预览后检查成片");}
  }
  double zoom=1,pps=10,startX;
  int handle,fromIndex;
  MixSegment drag;
  System.Windows.Shapes.Rectangle needle;
  static Brush Ink(string color){return (Brush)new BrushConverter().ConvertFromString(color);}
  void Draw(){
   track.Children.Clear();needle=null;
   if(plan==null)return;
   var scroll=Get<ScrollViewer>("scroll");
   double width=scroll.ViewportWidth>100?scroll.ViewportWidth:1240;
   pps=Math.Max(width/plan.duration,6)*zoom;
   track.Width=Math.Ceiling(plan.duration*pps);
   Label("scale").Text=zoom.ToString("0.##")+"×";
   var visual=new DrawingGroup();
   using(var d=visual.Open()){
    var grid=new Pen(Ink("#394956"),1);
    var caption=Ink("#A3BAC9");
    var face=new Typeface("Segoe UI");
    Action<string,double,double,Brush> text=(str,x,y,color)=>d.DrawText(
     new FormattedText(str,System.Globalization.CultureInfo.InvariantCulture,FlowDirection.LeftToRight,face,12,color,1.0),new Point(x,y));
    double step=pps>80?1:pps>35?2:pps>13?5:10;
    for(double t=0;t<=plan.duration;t+=step){
     double x=t*pps;
     d.DrawLine(grid,new Point(x,19),new Point(x,145));text(studio.Time(t),x+4,1,caption);
    }
    var palette=new[]{Ink("#235069"),Ink("#23485A"),Ink("#344869")};
    var wavePen=new Pen(Ink("#55CEB4"),1.25);
    var mark=Ink("#FFCE73");
    int slow=0,fast=0;
    bool song=plan.energy!=null&&plan.energy.Length>0;
    foreach(var s in plan.segments){
     double x=s.at*pps,widthPx=Math.Max(2,(double)s.frames/plan.settings.fps*pps-2);
     int idx=order.FindIndex(item=>item.id==s.id);if(idx<0)continue;
     var c=order[idx];
     d.PushClip(new RectangleGeometry(new Rect(x,24,widthPx,118)));
     d.DrawRoundedRectangle(palette[idx%3],null,new Rect(x,25,widthPx,60),5,5);
     d.DrawRectangle(Ink("#153934"),null,new Rect(x,88,widthPx,52));
     if(widthPx>33)text(Badge(c)+"   "+Path.GetFileName(c.source),x+11,31,Brushes.White);
     if(s.map!=null)foreach(var part in s.map){
      if(part[4]==1)continue;
      bool rise=part[4]>1;
      if(rise)fast++;else slow++;
      var color=Ink(rise?"#77C8FF":"#D8A9FF");
      double px=x+part[2]*pps,pw=(part[3]-part[2])*pps;
      d.DrawRectangle(color,null,new Rect(px,78,pw,4));
      if(pw>36)text(part[4].ToString("0.0")+"×",px+1,45,color);
     }
     if(s.accent.HasValue)d.DrawLine(new Pen(Brushes.White,1),new Point(s.accent.Value*pps,26),new Point(s.accent.Value*pps,55));
     foreach(var m in s.markers??s.marks.Select(t=>t-s.start).ToArray()){
      double mx=x+m*pps;
      d.DrawEllipse(mark,null,new Point(mx,66),4,4);
      d.DrawLine(new Pen(mark,1),new Point(mx,72),new Point(mx,82));
     }
     if(s.wave!=null&&s.wave.Length>0){
      for(int k=0;k<widthPx;k+=2){
       int a=(int)(k/widthPx*s.wave.Length),b=Math.Min(s.wave.Length,(int)((k+2)/widthPx*s.wave.Length)+1);
       int peak=0;for(int j=a;j<b;j++)peak=Math.Max(peak,s.wave[j]);
       double h=peak*(song?13.0:23.0)/255,cy=song?102:114;
       d.DrawLine(wavePen,new Point(x+k,cy-h),new Point(x+k,cy+h));
      }
     }
     if(c==Current)d.DrawRoundedRectangle(null,new Pen(Ink("#67E8C5"),2),new Rect(x+1,25,widthPx-2,115),5,5);
     foreach(double edge in new[]{x+3,x+widthPx-4})
      d.DrawLine(new Pen(c==Current?Brushes.White:caption,2),new Point(edge,45),new Point(edge,65));
     d.Pop();
    }
    Label("paceNote").Text=slow+fast==0?"":String.Format(Lang.T("慢放 {0}  ·  提速 {1}"),slow,fast);
    if(song){
     var musicColor=Ink("#7D72BE");
     for(int i=0;i<plan.energy.Length;i++){
      var h=plan.energy[i]*.20;
      d.DrawRectangle(musicColor,null,new Rect(i*pps/4,141-h,Math.Max(1,pps/4-.5),h));
     }
     double edge=-1;
     foreach(var part in plan.sections??new MusicSection[0]){
      double x=part.at*pps;
      if(x<edge)continue;
      string title=part.kind=="peak"?"PEAK":part.kind=="build"?"BUILD":part.kind=="lift"?"LIFT":part.kind=="hook"?"HOOK?":part.kind=="verse"?"VERSE?":"IN";
      d.DrawLine(new Pen(Brushes.White,1),new Point(x,119),new Point(x,142));
      text(title,x+4,120,Brushes.White);edge=x+46;
     }
    }
    d.DrawRectangle(Brushes.Transparent,null,new Rect(0,0,track.Width,147));
   }
   visual.Freeze();
   track.Children.Add(new Image{Source=new DrawingImage(visual),Width=track.Width,Height=147,Stretch=Stretch.Fill,IsHitTestVisible=false});
   needle=new System.Windows.Shapes.Rectangle{Width=2,Height=146,Fill=Ink("#FE936E"),IsHitTestVisible=false};
   track.Children.Add(needle);CursorAt(slider.Value);
  }
  void CursorAt(double t){
   Label("clock").Text=studio.Time(t)+"."+(int)((t%1)*100)+ " / "+studio.Time(slider.Maximum);
   if(needle==null)return;
   double x=pps*t;Canvas.SetLeft(needle,x);
   var scroll=Get<ScrollViewer>("scroll");
   if(playing&&(x>scroll.HorizontalOffset+scroll.ViewportWidth-10||x<scroll.HorizontalOffset))
    scroll.ScrollToHorizontalOffset(Math.Max(0,x-25));
  }
  MixSegment At(double x){return plan.segments.LastOrDefault(s=>s.at*pps<=x)??plan.segments[0];}
  int Edge(MixSegment s,Point p){
   if(p.Y<24||p.Y>85)return 0;
   double delta=p.X-s.at*pps,span=pps*s.frames/plan.settings.fps;
   return delta<Math.Min(8,span*.28)?-1:span-delta<Math.Min(10,span*.28)?1:0;
  }
  double Cut(double x){
   double t=(x-startX)/pps;
   double anchor=handle<0?0:drag.frames/(double)plan.settings.fps;
   t=Delta(drag,anchor,anchor+t);
   t=Math.Round(t*plan.settings.fps)/plan.settings.fps;
   return handle<0?Math.Max(drag.left,Math.Min(drag.max_start,drag.start+t)):Math.Min(drag.right,Math.Max(drag.min_end,drag.end+t));
  }
  void Timeline(){
   track.MouseLeftButtonDown+=(sender,e)=>{
    if(plan==null||running)return;
    Play(false);var p=e.GetPosition(track);drag=At(p.X);startX=p.X;
    fromIndex=order.FindIndex(c=>c.id==drag.id);
    handle=p.Y<24||p.Y>=86?2:Edge(drag,p);
    list.SelectedIndex=fromIndex;Range(drag);Seek(p.X/pps);
    track.CaptureMouse();e.Handled=true;
   };
   track.MouseMove+=(sender,e)=>{
    if(plan==null)return;
    var p=e.GetPosition(track);
    if(drag==null){
     track.Cursor=Edge(At(p.X),p)!=0?Cursors.SizeWE:p.Y<24||p.Y>=86?Cursors.Hand:Cursors.SizeAll;return;
    }
    if(handle==2){Seek(p.X/pps);return;}
    CursorAt(Math.Max(0,Math.Min(plan.duration,p.X/pps)));
    if(handle!=0)Label("range").Text=(handle<0?"IN   ":"OUT   ")+Cut(p.X).ToString("0.000")+"s";
    else Message(Lang.T("移动到位置 ")+(1+order.FindIndex(c=>c.id==At(p.X).id)));
    var scroll=Get<ScrollViewer>("scroll");double off=p.X-scroll.HorizontalOffset;
    if(off<18||off>scroll.ViewportWidth-18)scroll.ScrollToHorizontalOffset(scroll.HorizontalOffset+(off<18?-14:14));
   };
   track.MouseLeftButtonUp+=(sender,e)=>{
    if(drag==null)return;
    double x=e.GetPosition(track).X;var shot=drag;
    double cut=handle==2||handle==0?0:Cut(x);
    drag=null;track.ReleaseMouseCapture();
    if(Math.Abs(x-startX)<3||handle==2)return;
    if(handle==0){Move(order.FindIndex(c=>c.id==At(x).id)-fromIndex);return;}
    bounds[shot.token]=new[]{handle<0?cut:shot.start,handle>0?cut:shot.end};
    Change(fromIndex);
   };
   track.LostMouseCapture+=(s,e)=>{drag=null;};
   Btn("plus").Click+=(s,e)=>{zoom=Math.Min(16,zoom*2);Draw();Get<ScrollViewer>("scroll").ScrollToHorizontalOffset(slider.Value*pps-160);};
   Btn("minus").Click+=(s,e)=>{zoom=Math.Max(1,zoom/2);Draw();Get<ScrollViewer>("scroll").ScrollToHorizontalOffset(slider.Value*pps-160);};
   Get<ScrollViewer>("scroll").SizeChanged+=(s,e)=>Draw();
  }
  WindowState former;
  void Full(){
   full=!full;
   if(full){former=ui.WindowState;ui.WindowState=WindowState.Normal;ui.WindowStyle=WindowStyle.None;ui.WindowState=WindowState.Maximized;}
   else{ui.WindowState=WindowState.Normal;ui.WindowStyle=WindowStyle.SingleBorderWindow;ui.WindowState=former;}
   var center=Get<Grid>("center");var row=(Grid)center.Parent;var root=(Grid)row.Parent;
   foreach(UIElement el in root.Children)if(el!=row)el.Visibility=full?Visibility.Collapsed:Visibility.Visible;
   foreach(UIElement el in row.Children)if(el!=center)el.Visibility=full?Visibility.Collapsed:Visibility.Visible;
   Grid.SetRow(row,full?0:1);Grid.SetRowSpan(row,full?4:1);
   Grid.SetColumn(center,full?0:1);Grid.SetColumnSpan(center,full?3:1);
   Btn("full").Content=Lang.T(full?"退出全屏":"全屏");
  }
  bool stepping;
  readonly DispatcherTimer scrub=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(140)};
  int seekVersion;
  async void Still(){
   scrub.Stop();
   if(ready||plan==null||running||testMode)return;
   if(stepping){scrub.Start();return;}
   var seg=At(slider.Value*pps);
   var clip=order.First(c=>c.id==seg.id);
   double time=Math.Max(seg.start,Math.Min(seg.end-.02,SourceAt(seg,slider.Value-seg.at)));
   await ReadFrame(clip.source,time,-1);
  }
  async void Step(int amount){
   if(!ready||stepping||running)return;
   Play(false);
   int fps=plan.settings.fps;
   int frame=Math.Min(plan.segments.Sum(s=>s.frames)-1,Math.Max(0,(int)Math.Round(slider.Value*fps)+amount));
   double t=(double)frame/fps;Seek(t);await ReadFrame(preview,t,frame);
  }
  async System.Threading.Tasks.Task ReadFrame(string file,double t,int frame){
   int version=seekVersion;stepping=true;
   try{

    var bytes=await System.Threading.Tasks.Task.Run(()=>{
     string exe=Directory.GetFiles(Path.Combine(studio.root,"tools"),"ffmpeg.exe",SearchOption.AllDirectories).First();
     var info=new System.Diagnostics.ProcessStartInfo(exe,"-v error -nostdin -ss "+t.ToString("F8",System.Globalization.CultureInfo.InvariantCulture)+" -i "+studio.Q(file)+" -frames:v 1 -f image2pipe -vcodec png -");
     info.UseShellExecute=false;info.CreateNoWindow=true;info.RedirectStandardOutput=true;
     using(var proc=System.Diagnostics.Process.Start(info))using(var data=new MemoryStream()){
      proc.StandardOutput.BaseStream.CopyTo(data);proc.WaitForExit();return data.ToArray();
     }
    });
    if(version!=seekVersion||playing||running)return;
    var pic=new BitmapImage();
    using(var stream=new MemoryStream(bytes)){pic.BeginInit();pic.CacheOption=BitmapCacheOption.OnLoad;pic.StreamSource=stream;pic.EndInit();}
    Get<Image>("still").Source=pic;if(frame>=0)Label("clock").Text="#"+(frame+1)+"   "+t.ToString("0.000")+" s";
   }catch(Exception e){Message(e.Message);}finally{stepping=false;}
  }
  public class Intent {
   public int seconds {get;set;} public int minimum {get;set;}
   public bool headshot {get;set;} public bool union {get;set;} public bool sniper {get;set;}
   public bool today {get;set;} public bool ace_last {get;set;} public bool aim {get;set;}
   public bool best {get;set;} public string pace {get;set;}
  }
  public class Proposal {
   public MixRequest options {get;set;} public Intent intent {get;set;}
   public double seconds {get;set;} public int kills {get;set;} public int skipped {get;set;}
   public string pinned {get;set;} public string[] labels {get;set;}
  }
  string Describe(Proposal p){
   var q=p.intent;
   var parts=new List<string>();
   if(q.seconds>0)parts.Add(Lang.T("目标约 ")+q.seconds+"s");
   if(q.today)parts.Add(Lang.T("今天修改的录像"));
   if(q.headshot)parts.Add(Lang.T("爆头"));
   if(q.minimum>1)parts.Add((q.union?Lang.T("或 "):"")+"≥ "+q.minimum+"K");
   if(q.sniper)parts.Add(Lang.T("开镜狙击候选，需人工复核"));
   if(q.aim)parts.Add(Lang.T("尽量保留前 5 秒瞄准"));
   if(q.best)parts.Add(Lang.T("精彩度优先"));
   if(q.ace_last)parts.Add(p.pinned==null?Lang.T("无完整 ACE"):Lang.T("压轴 ACE ")+p.pinned);
   parts.Add(p.options.cut=="smart"?Lang.T("动态精剪"):Lang.T("首末杀连续"));
   string result=String.Join("   ·   ",parts)+"\n\n"+
    String.Format(Lang.T("{0} 个回合，{1} 杀，预计 {2} 秒，跳过 {3} 组难以分开的击杀"),p.labels.Length,p.kills,p.seconds,p.skipped);
   return result+"\n"+String.Join("   →   ",p.labels);
  }
  string lastBrief="";
  void Director(){
   if(running)return;
   Play(false);
   var dialog=new Window{Title=Lang.T("AI 导演"),Owner=ui,Width=690,Height=595,MinWidth=520,MinHeight=460,
    Background=Ink("#141F2A"),Foreground=Brushes.White,FontFamily=ui.FontFamily,FontSize=14,
    WindowStartupLocation=WindowStartupLocation.CenterOwner,Resources=ui.Resources};
   var body=new DockPanel{Margin=new Thickness(24)};dialog.Content=body;
   var left=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
   var go=new Button{Content=Lang.T("生成方案"),Padding=new Thickness(20,10,20,10)};
   var accept=new Button{Content=Lang.T("采用到时间轴"),IsEnabled=false,Margin=new Thickness(10,0,0,0),Background=Ink("#60DEBA"),Foreground=Ink("#102C28"),Padding=new Thickness(20,10,20,10)};
   left.Children.Add(go);left.Children.Add(accept);
   DockPanel.SetDock(left,Dock.Bottom);body.Children.Add(left);
   var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);body.Children.Add(top);
   top.Children.Add(new TextBlock{Text=Lang.T("AI 导演"),FontSize=23,FontWeight=FontWeights.Bold});
   top.Children.Add(new TextBlock{Text=String.Format(Lang.T("在当前 {0} 个回合中重新选片。采用会重建切点，可撤销。"),order.Count),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,10),Foreground=Ink("#A9C3D1")});
   var input=new TextBox{Text=lastBrief,Height=92,AcceptsReturn=true,TextWrapping=TextWrapping.Wrap,MaxLength=600,
    VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Padding=new Thickness(12),Background=Ink("#0C151C"),Foreground=Brushes.White,CaretBrush=Brushes.White,BorderBrush=Ink("#3D685F")};
   top.Children.Add(input);
   var examples=new WrapPanel{Margin=new Thickness(0,8,0,12)};
   foreach(string prompt in new[]{"一分钟左右，爆头或三杀以上，最好的一组 ACE 放最后，快节奏","今天的狙击枪击杀，保留瞄准过程","只要三杀以上，保留完整交火"}){
    string brief=Lang.T(prompt);
    var b=new Button{Content=brief.Substring(0,Math.Min(Lang.Code=="zh"?9:18,brief.Length))+"…",ToolTip=brief,Margin=new Thickness(0,0,7,0)};
    b.Click+=(s,e)=>input.Text=brief;examples.Children.Add(b);
   }
   top.Children.Add(examples);
   var models=new ComboBox{ItemsSource=new[]{Lang.T("快速规则 · 不加载模型"),"Qwen3-VL 8B  /  "+Lang.T("本地"),"Gemma 4 12B  /  "+Lang.T("本地")},
    SelectedIndex=studio.backend==1&&studio.IsReady("gemma")?2:studio.IsReady("qwen")?1:studio.IsReady("gemma")?2:0};
   top.Children.Add(models);
   top.Children.Add(new TextBlock{Text=Lang.T("仅本机处理。狙击筛选需要本地模型，会漏掉未开镜击杀。单杀需在逐杀模式下选入。"),
    TextWrapping=TextWrapping.Wrap,Foreground=Ink("#9AB5C6"),FontSize=12,Margin=new Thickness(0,8,0,12)});
   var result=new TextBlock{TextWrapping=TextWrapping.Wrap,Foreground=Ink("#9DE4D1")};
   body.Children.Add(new ScrollViewer{Content=result,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(0,0,0,12)});
   Proposal proposal=null;
   Action reset=()=>{accept.IsEnabled=false;proposal=null;result.Text="";};
   input.TextChanged+=(s,e)=>reset();models.SelectionChanged+=(s,e)=>reset();
   dialog.Closing+=(s,e)=>{if(running)e.Cancel=true;};
   go.Click+=async(s,e)=>{
    if(running){studio.B("cancel").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));return;}
    if(String.IsNullOrWhiteSpace(input.Text)){input.Focus();return;}
    reset();lastBrief=input.Text.Trim();
    string backend=new[]{"rules","qwen","gemma"}[models.SelectedIndex];
    if(backend!="rules"&&!studio.IsReady(backend)){result.Text=Lang.T("请先在设置中下载所选模型，或改用快速规则");return;}
    running=true;studio.SetBusy(true);top.IsEnabled=false;
    go.Content=Lang.T("停止任务");result.Text=Lang.T("正在本地核对选片条件…");
    try{
     var file=FileIn("director.request.json");
     File.WriteAllText(file,studio.json.Serialize(new{prompt=lastBrief,options=Options()}));
     await studio.Run(studio.work,"director --backend "+backend);
     proposal=studio.json.Deserialize<Proposal>(File.ReadAllText(FileIn("director.proposal.json")));
     result.Text=Describe(proposal);accept.IsEnabled=true;
    }catch(OperationCanceledException){result.Text=Lang.T("操作已停止，已完成的本地缓存仍然保留");}
     catch(Exception ex){result.Text=ex.Message;}
     finally{running=false;studio.SetBusy(false);top.IsEnabled=true;go.Content=Lang.T("生成方案");}
   };
   accept.Click+=(s,e)=>dialog.DialogResult=true;
   dialog.Loaded+=(s,e)=>input.Focus();
   if(dialog.ShowDialog()==true&&proposal!=null){
    Apply(studio.json.Serialize(proposal.options));Change(0);
   }
  }
  public MixWindow(Studio owner,List<Clip> picks,string testImage){
   studio=owner;pool=picks;request=FileIn("montage.request.json");preview=FileIn("montage.preview.mp4");
   using(var input=File.OpenRead(Path.Combine(owner.root,"Montage.xaml")))ui=(Window)XamlReader.Load(input);
   Lang.Bind(ui)();
   player=Get<MediaElement>("video");slider=Get<Slider>("seek");list=Get<ListBox>("shots");track=Get<Canvas>("timeline");
   Auto(pool);
   if(File.Exists(request))try{Apply(File.ReadAllText(request));}catch(ArgumentException){Auto(pool);}
   Label("format").Text=(owner.Index("mode")==0?"3K+  ·  ":Lang.T("逐杀 " )+"  ·  ")+
    (owner.Index("style")==1?"9:16":"16:9")+"   /   "+new[]{"1080p30","1080p60","1440p60"}[owner.Index("quality")];
   list.SelectionChanged+=(s,e)=>{
    if(updating||list.SelectedIndex<0)return;Inspect();Draw();
    if(plan!=null){var shot=plan.segments.FirstOrDefault(a=>a.id==Current.id);if(shot!=null)Seek(shot.at);}
   };
   Btn("music").Click+=(s,e)=>{
    var d=new OpenFileDialog{Filter="Audio|*.mp3;*.wav;*.flac;*.m4a;*.ogg;*.aac"};
    if(d.ShowDialog(ui)==true){music=d.FileName;Change(list.SelectedIndex);}
   };
   Btn("clearMusic").Click+=(s,e)=>{music="";Change(list.SelectedIndex);};
   Btn("up").Click+=(s,e)=>Move(-1);Btn("down").Click+=(s,e)=>Move(1);
   Btn("drop").Click+=(s,e)=>{int i=list.SelectedIndex;if(i>=0&&order.Count>1){order.RemoveAt(i);Change(i);}};
   Btn("restore").Click+=(s,e)=>{order.Clear();order.AddRange(pool);omit.Clear();bounds.Clear();Change(0);};
   Btn("reset").Click+=(s,e)=>{Auto(order.ToArray());Change(0);};
   foreach(string id in new[]{"fx","level","pace","speed","mix"})Box(id).SelectionChanged+=(s,e)=>{
    if(updating)return;if(s==Box("pace"))bounds.Clear();Change(list.SelectedIndex);
   };
   Btn("make").Click+=(s,e)=>Make(false);Btn("save").Click+=(s,e)=>Make(true);
   Btn("exportTab").Click+=(s,e)=>{if(ready)Btn("save").Focus();else Make(false);};
   Btn("smartEdit").Click+=(s,e)=>SmartEdit();
   Btn("cached").Click+=(s,e)=>ClearCache();
   Btn("combine").Click+=(s,e)=>EditMix();
   Btn("reference").Click+=(s,e)=>ReferenceDialog();
   Btn("director").Click+=(s,e)=>Director();
   Btn("back").Click+=(s,e)=>ui.Close();Btn("settings").Click+=(s,e)=>{ui.Close();studio.ShowModels();};
   Btn("stopTask").Click+=(s,e)=>studio.B("cancel").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
   Btn("play").Click+=(s,e)=>Play(!playing);
   Btn("undo").Click+=(s,e)=>History(-1);Btn("redo").Click+=(s,e)=>History(1);
   Btn("full").Click+=(s,e)=>Full();Btn("prev").Click+=(s,e)=>Step(-1);Btn("next").Click+=(s,e)=>Step(1);
   ui.PreviewKeyDown+=(s,e)=>{
    if(Keyboard.FocusedElement is TextBox)return;
    if(e.Key==Key.Escape&&full)Full();
    else if(e.Key==Key.F11)Full();
    else if(running)return;
    else if(e.Key==Key.Z&&Keyboard.Modifiers==ModifierKeys.Control)History(-1);
    else if(e.Key==Key.Y&&Keyboard.Modifiers==ModifierKeys.Control)History(1);
    else if(e.Key==Key.Space&&ready)Play(!playing);
    else if(e.Key==Key.Left||e.Key==Key.Right)Step(e.Key==Key.Left?-1:1);
    else return;e.Handled=true;
   };
   player.MediaEnded+=(s,e)=>{Play(false);Seek(0);};
   player.MediaFailed+=(s,e)=>{Play(false);Message(e.ErrorException.Message);};
   slider.ValueChanged+=(s,e)=>{if(!ticking&&plan!=null){Play(false);Seek(slider.Value);}};
   scrub.Tick+=(s,e)=>Still();Timeline();Refresh(0);
   if(testImage!=null){
    if(order.Count>1){var first=order[0];Move(1);if(order[1]!=first||Btn("save").IsEnabled)throw new Exception("Mix order");Move(-1);}
    if(File.Exists(FileIn("montage.layout.json"))){
     var candidate=studio.json.Deserialize<MixPlan>(File.ReadAllText(FileIn("montage.layout.json")));
     if(candidate.segments.All(a=>order.Any(c=>c.id==a.id))){plan=candidate;slider.Maximum=plan.duration;Refresh(0);}
    }
    var element=(FrameworkElement)ui.Content;
    element.Measure(new Size(1320,830));element.Arrange(new Rect(0,0,1320,830));element.UpdateLayout();
    var bmp=new RenderTargetBitmap(1320,830,96,96,PixelFormats.Pbgra32);bmp.Render(element);
    var png=new PngBitmapEncoder();png.Frames.Add(BitmapFrame.Create(bmp));using(var f=File.Create(testImage))png.Save(f);
    return;
   }
   ui.Owner=studio.w;
   ui.Width=Math.Min(ui.Width,SystemParameters.WorkArea.Width);ui.Height=Math.Min(ui.Height,SystemParameters.WorkArea.Height);
   ui.SizeChanged+=(s,e)=>{
    double scale=Math.Min(1,Math.Min((ui.ActualWidth-20)/1300,(ui.ActualHeight-46)/808));
    ((FrameworkElement)ui.Content).LayoutTransform=new ScaleTransform(Math.Max(.5,scale),Math.Max(.5,scale));
   };
   timer.Tick+=(s,e)=>Clock();timer.Start();
   ui.Loaded+=(s,e)=>Change(0);
   ui.Closing+=(s,e)=>{if(running)e.Cancel=true;};
   try{ui.ShowDialog();}finally{++seekVersion;scrub.Stop();timer.Stop();player.Close();}
  }
 }
}
