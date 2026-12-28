using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using System.Web.Script.Serialization;
using System.ComponentModel;
using System.Threading.Tasks;
using Microsoft.Win32;
using Forms = System.Windows.Forms;

public class Kill {public double? ability_after {get;set;} public double? seen {get;set;} public double? ability_time {get;set;} public double time {get;set;} public string victim {get;set;}}
public class Clip : INotifyPropertyChanged {
 public Kill[] events {get;set;}
 public bool live {get;set;}
 public string id {get;set;} public string player {get;set;} public string score {get;set;}
 public string source {get;set;} public string thumbnail {get;set;} public string evidence {get;set;}
 public string first_tc {get;set;} public string last_tc {get;set;}
 public int kills {get;set;} public double first {get;set;} public double last {get;set;}
 public double duration {get;set;} public bool eligible {get;set;} public bool selected {get;set;}
 public string[] flags {get;set;} public double[] limits {get;set;}
 public double[][] cuts {get;set;} public double[][] classic_cuts {get;set;}
 public int? highlight {get;set;} public int headshots {get;set;} public int fast_kills {get;set;}
 public int? min_hp {get;set;} public int solo_vs {get;set;}
 public Dictionary<string,object> model {get;set;}
 public event PropertyChangedEventHandler PropertyChanged;
 public Action Changed;
 bool pick;
 public bool Pick {get{return pick;}set{if(value==pick)return;pick=value;
  if(PropertyChanged!=null)PropertyChanged(this,new PropertyChangedEventArgs("Pick"));
  if(Changed!=null)Changed();
 }}
 public string Label {get{return kills==5?"ACE":kills+"K";}}
 public string RoundLabel {get{
  var parts=(score??"").Split('-');int left,right;
  if(parts.Length!=2||!Int32.TryParse(parts[0],out left)||!Int32.TryParse(parts[1],out right))return "";
  return Lang.T("第 ")+(left+right+1)+Lang.T(" 回合    /    比分 ")+score+"    /    ";
 }}
 public string Badge {get{return !eligible?"#98AAB1":kills==5?"#CF5458":kills==4?"#715FA4":"#247E7C";}}
 public string Timing {get{return kills==1?first_tc:first_tc.Substring(0,8)+" - "+last_tc.Substring(0,8);}}
 public string Hint {get{return !eligible?Lang.T("短版"):model!=null?(Agree?(model.ContainsKey("retry")?Lang.T("重读"):Lang.T("一致")):Lang.T("需复核")):flags.Length>0?Lang.T("留意"):"";}}
 public bool Agree {get{return model!=null && model.ContainsKey("agrees") && (bool)model["agrees"];}}
 public string Opinion {get{
    if(model==null)return "";
    var result=(Dictionary<string,object>)model["result"];
    return (Agree?Lang.T("复核一致"):Lang.T("复核有分歧"))+" · "+model["name"]+"    "+(result.ContainsKey("reason")?Lang.Reason(Convert.ToString(result["reason"])):"");
 }}
}
public class Draft {
 public string[] picks {get;set;}
 public string current {get;set;}
 public int mode {get;set;} public int quality {get;set;} public int style {get;set;} public int cut {get;set;}
}
partial class Studio {
 readonly string root=AppDomain.CurrentDomain.BaseDirectory;
 string work, output, progressPath, lastError="";
 string cancelPath;
 Window w; MediaElement movie; Slider seek; ListBox items;
 List<Clip> rows=new List<Clip>();
 JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=50000000};
 T N<T>(string name) where T:class {return w.FindName(name) as T;}
 TextBlock Text(string name){return N<TextBlock>(name);}
 Button B(string name){return N<Button>(name);}
 int Index(string name){return N<ComboBox>(name).SelectedIndex;}
 Clip Current {get{return (Clip)items.SelectedItem;}}
 bool busy, loading, playing, ticking, mass;
 double expected;
 double[][] playingCuts;
 bool Multi(Clip a){return a.kills>=3&&!String.IsNullOrEmpty(a.score);}
 bool VisibleClip(Clip a){return Index("mode")!=0||Multi(a);}
 bool dirty,restoring,draftFailed;
 void SaveDraft(){
  if(inLibrary||testMode||restoring||!dirty||rows.Count==0||!Directory.Exists(work))return;
  try{
   draftFailed=false;
   var state=new Draft{picks=rows.Where(a=>a.Pick).Select(a=>a.id).ToArray(),current=Current==null?null:Current.id,
        mode=Index("mode"),quality=Index("quality"),style=Index("style"),cut=Index("cut")};
   string f=Path.Combine(work,"draft.json");
   File.WriteAllText(f+".tmp",json.Serialize(state));
   if(File.Exists(f))File.Replace(f+".tmp",f,null);else File.Move(f+".tmp",f);
   dirty=false;
  }catch(Exception e){dirty=false;draftFailed=true;Status(Lang.T("无法保存审核草稿  ")+e.Message);}
 }
 double[][] Cuts(Clip a){
  if(Index("style")!=2&&Index("cut")!=1&&a.cuts!=null)
   return Index("cut")==2&&a.classic_cuts!=null?a.classic_cuts:a.cuts;
  return new[]{new[]{A(a),Z(a)}};
 }
 double SourceTime(double t){
  foreach(var range in playingCuts){double len=range[1]-range[0];if(t<len)return range[0]+t;t-=len;}
  return playingCuts.Last()[1];
 }
 readonly double[] pre={3,2,5},post={2.5,1.5,4};
 public Studio(){
  InitData();
  Lang.Init(root,home);
  using(var s=File.OpenRead(Path.Combine(root,"Studio.xaml")))w=(Window)XamlReader.Load(s);
  SetupLanguage();
  ReadPreferences();
  if(!testMode){
   w.MinWidth=880;w.MinHeight=570;
   w.Width=Math.Min(w.Width,SystemParameters.WorkArea.Width);
   w.Height=Math.Min(w.Height,SystemParameters.WorkArea.Height);
   w.SizeChanged+=(s,e)=>{
    double scale=Math.Min(1,Math.Min((w.ActualWidth-24)/1180,(w.ActualHeight-44)/770));
    ((FrameworkElement)w.Content).LayoutTransform=new ScaleTransform(Math.Max(.6,scale),Math.Max(.6,scale));
   };
  }
  items=N<ListBox>("items");movie=N<MediaElement>("movie");seek=N<Slider>("seek");
  try{
   var config=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(home,"config.json")));
   var model=(Dictionary<string,object>)config["model"];
   customModel=(string)model["backend"]!="bundled";
  }catch(Exception){Status(Lang.T("请检查 config.json 的模型设置"));}
  B("montage").Click+=(s,e)=>{if(inLibrary)Scan(true);else ShowMontage(null);};
  B("reference").Click+=(s,e)=>{Stop();ShowReference(w,null,null);};
  B("models").Click+=(s,e)=>ShowModels();
  work=Path.Combine(home,"review");
  SetupLibrary();
  B("files").Click+=(s,e)=>Open(Directory.Exists(work)?work:home);
  B("source").Click+=(s,e)=>{if(Current!=null)Open(Current.source);};
  N<Image>("proof").MouseLeftButtonUp+=(s,e)=>{if(Current!=null)Open(Path.Combine(work,Current.evidence));};
  B("choose").Click+=(s,e)=>Choose(true);
  B("clear").Click+=(s,e)=>Choose(false);
  B("verify").Click+=(s,e)=>Verify();
  B("cancel").Click+=(s,e)=>{
   if(cancelPath==null)return;
   try{File.WriteAllText(cancelPath,"stop");B("cancel").IsEnabled=false;Status(Lang.T("正在停止，复核会等待本条读数完成…"));}
   catch(Exception ex){Error(ex);}
  };
  B("export").Click+=(s,e)=>Export();
  B("play").Click+=(s,e)=>Play();
  w.PreviewKeyDown+=(s,e)=>{
   if(busy||inLibrary||Current==null||Keyboard.FocusedElement is TextBox||Keyboard.Modifiers!=ModifierKeys.None)return;
   if(new[]{"mode","style","quality","filter","inputMode","cut"}.Any(k=>N<ComboBox>(k).IsDropDownOpen))return;
   if(e.Key==Key.Space){e.Handled=true;if(!e.IsRepeat)Play();return;}
   if(e.Key>=Key.D1&&e.Key<=Key.D9){e.Handled=true;if(!e.IsRepeat)Jump((int)e.Key-(int)Key.D1);return;}
   if(e.Key!=Key.A&&e.Key!=Key.X&&e.Key!=Key.Down&&e.Key!=Key.Up)return;
   e.Handled=true;if(e.IsRepeat&&(e.Key==Key.A||e.Key==Key.X))return;
   if(e.Key==Key.A&&Current.eligible)Current.Pick=true;
   if(e.Key==Key.X)Current.Pick=false;
   items.SelectedIndex=Math.Max(0,Math.Min(items.Items.Count-1,items.SelectedIndex+(e.Key==Key.Up?-1:1)));
   items.ScrollIntoView(Current);
  };
  N<ComboBox>("quality").SelectionChanged+=(s,e)=>dirty=true;
  N<ComboBox>("filter").SelectionChanged+=(s,e)=>Refresh();
  N<ComboBox>("style").SelectionChanged+=(s,e)=>{N<ComboBox>("cut").IsEnabled=Index("style")!=2;if(Index("style")==2)N<ComboBox>("cut").SelectedIndex=1; ShowClip();Stats();};
  N<ComboBox>("mode").SelectionChanged+=(s,e)=>{if(inLibrary)return;mass=true;foreach(var a in rows)if(!VisibleClip(a))a.Pick=false;mass=false;N<ComboBox>("filter").SelectedIndex=0;Refresh();};
  N<ComboBox>("cut").SelectionChanged+=(s,e)=>{ShowClip();Stats();};
  items.SelectionChanged+=(s,e)=>{ShowClip();dirty=true;};
  movie.MediaOpened+=(s,e)=>{if(Current==null||!loading)return;loading=false;movie.Position=TimeSpan.FromSeconds(SourceTime(seek.Value));
   N<Image>("poster").Visibility=Visibility.Collapsed;if(playing)movie.Play();};
  movie.MediaFailed+=(s,e)=>{Stop();Status(Lang.T("系统播放器无法解码，可点「查看原片」用默认播放器核对"));};
  movie.MediaEnded+=(s,e)=>Pause();
  seek.ValueChanged+=(s,e)=>{if(!ticking && movie.Source!=null&&!loading)movie.Position=TimeSpan.FromSeconds(SourceTime(seek.Value));Clock();};
  var timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(220)};
  timer.Tick+=(s,e)=>Tick();timer.Start();
  w.Closing+=(s,e)=>{if(busy){e.Cancel=true;Status(Lang.T("请等待当前任务结束再退出。"));}else {
   SaveDraft();Stop();
   try{
    string marker=Path.Combine(home,"library-active.flag");
    if(inLibrary)File.WriteAllText(marker,"1");
    else if(File.Exists(marker))File.Delete(marker);
   }catch(IOException){}catch(UnauthorizedAccessException){}
  }};
  var last=Path.Combine(home,"last-project.txt");
  if(File.Exists(last)&&File.Exists(Path.Combine(File.ReadAllText(last),"candidates.json")))work=File.ReadAllText(last);
  if(File.Exists(Path.Combine(work,"candidates.json")))Load(work,false);else {SetBusy(false);ShowClip();DisplayLibrary(true);}
  if(!testMode&&bin.Count>0&&File.Exists(Path.Combine(home,"library-active.flag")))DisplayLibrary(true);
 }
 void Open(string p){try{Process.Start(new ProcessStartInfo(p){UseShellExecute=true});}catch(Exception e){Status(e.Message);}}
 void Status(string s){Text("status").Text=s;Text("status").ToolTip=s;}
 void Error(Exception e){Status(e.Message);MessageBox.Show(w,e.Message,"VALCUT",MessageBoxButton.OK,MessageBoxImage.Warning);}
 void Load(string path,bool preserve){
  SaveDraft();restoring=true;
  try{
   Draft draft=null;
   string draftFile=Path.Combine(path,"draft.json");
   if(!testMode&&File.Exists(draftFile)){
    try{draft=json.Deserialize<Draft>(File.ReadAllText(draftFile));}catch{draft=null;}
   }
   var picks=new HashSet<string>(rows.Where(a=>a.Pick).Select(a=>a.id));
   if(!preserve&&draft!=null&&draft.picks!=null){
    picks=new HashSet<string>(draft.picks);
    N<ComboBox>("mode").SelectedIndex=Math.Max(0,Math.Min(2,draft.mode));
    N<ComboBox>("quality").SelectedIndex=Math.Max(0,Math.Min(2,draft.quality));
    N<ComboBox>("style").SelectedIndex=Math.Max(0,Math.Min(2,draft.style));
    N<ComboBox>("cut").SelectedIndex=Index("style")==2?1:Math.Max(0,Math.Min(2,draft.cut));
   }
   var all=json.Deserialize<List<Clip>>(File.ReadAllText(Path.Combine(path,"candidates.json")));
   foreach(var a in all){
    if(a.flags==null||a.id==null||a.first_tc==null||a.limits==null)throw new Exception(Lang.T("无法识别的审核项目"));
    a.Pick=a.eligible&&VisibleClip(a)&&(preserve||draft!=null?picks.Contains(a.id):a.selected);a.Changed=Stats;
   }
   rows=all;work=path;
   reviewState=null;
   DisplayLibrary(false);
   if(!preserve)N<ComboBox>("filter").SelectedIndex=0;
   Refresh();SetBusy(false);
   if(draft!=null){
    var lastClip=rows.FirstOrDefault(a=>a.id==draft.current);
    if(lastClip!=null&&items.Items.Contains(lastClip)){items.SelectedItem=lastClip;items.ScrollIntoView(lastClip);}
   }
   if(!testMode)File.WriteAllText(Path.Combine(home,"last-project.txt"),path);
   Status(rows.Count==0?Lang.T("未检出可确认的击杀。请检查录像类型、视角名或固定玩家设置。"):Lang.T("已打开  ")+path);
  }catch(Exception e){if(testMode)throw;Error(e);}finally{restoring=false;dirty=false;}
 }
 void Refresh(){
  var current=Current;
  int f=Index("filter");
  var visible=rows.Where(VisibleClip);
  if(f==8)visible=visible.OrderByDescending(a=>a.highlight??-1);
  items.ItemsSource=visible.Where(r=>f==0||f==8||(f==5?r.Pick:f==6?r.model!=null&&!r.Agree:r.kills==(f==7?1:6-f))).ToList();
  B("choose").Content=f==0?Lang.T("选择完整片段并去重"):Lang.T("仅选本页并去重");
  if(current!=null&&items.Items.Contains(current))items.SelectedItem=current;
  else if(items.Items.Count>0)items.SelectedIndex=0;
  Stats();ShowClip();
 }
 void Choose(bool all){
  var set=new HashSet<string>();
  mass=true;
  foreach(var a in rows.OrderByDescending(a=>a.kills).ThenByDescending(a=>a.duration)){
    a.Pick=all&&items.Items.Contains(a)&&a.eligible&&!set.Any(i=>a.flags.Contains("疑似重复 "+i));
    if(a.Pick)set.Add(a.id);
  }
  mass=false;Refresh();
 }
 double A(Clip r){
  var first=r.events!=null&&r.events.Length>0?r.events[0].ability_time??r.first:r.first;
  return Math.Max(r.limits[0],first-pre[Index("style")]);
 }
 double Z(Clip r){
  double end=r.last+post[Index("style")];
  if(r.events!=null&&r.events.Length>0){
   var ev=r.events.Last();
   if(ev.seen.HasValue)end=Math.Max(end,ev.seen.Value+.25);
   if(ev.ability_after.HasValue)end=Math.Max(end,ev.ability_after.Value+1.25);
  }
  return Math.Min(r.limits[1],end);
 }
 string Time(double t){return ((int)t/60).ToString("00")+":"+((int)t%60).ToString("00");}
 void Stats(){
  if(mass)return;
  dirty=true;
  var picks=rows.Where(a=>a.Pick).ToList();
  expected=picks.Sum(a=>Cuts(a).Sum(pair=>pair[1]-pair[0]));
  Text("picked").Text=Index("mode")==2?
   Lang.T("逐杀 ")+Time(expected)+Lang.T("    /    多杀 ")+Time(picks.Where(Multi).Sum(a=>Cuts(a).Sum(c=>c[1]-c[0]))):
   Lang.T("已选 ")+picks.Sum(a=>a.kills)+Lang.T(" 杀   /   ")+Time(expected);
  Text("title").Text=Lang.T("候选  ")+rows.Count(VisibleClip);
  Text("summary").Text=rows.Count==0?Lang.T("先导入录像或文件夹"):String.Join("    ",new[]{5,4,3,2,1}.Where(k=>k>=3||Index("mode")!=0).Select(k=>(k==5?"ACE":k+Lang.T("杀"))+" "+rows.Count(a=>VisibleClip(a)&&a.kills==k)));
  Text("emptyTitle").Text=rows.Count==0?Lang.T("把录像或文件夹拖到这里"):Lang.T("当前条件下没有片段");
  Text("emptyHelp").Text=rows.Count==0?Lang.T("先加入素材箱，勾选后再识别"):Lang.T("试试切换选片模式或筛选条件");
  B("verify").IsEnabled=!busy&&picks.Count>0;
  B("export").Content=Index("mode")==2?Lang.T("确认导出双版本"):Lang.T("确认并导出 MP4");
  B("export").IsEnabled=!busy&&picks.Count>0&&(Index("mode")!=2||picks.Any(Multi));
 }
 void SetBusy(bool on){
  busy=on;
  N<Border>("library").IsEnabled=!on;
  N<TextBox>("player").IsEnabled=!on;
  RefreshMedia();
  foreach(var k in new[]{"choose","clear","file","folder","open","models","montage","reference","language","libraryTab","reviewTab"})B(k).IsEnabled=!on;
  foreach(var k in new[]{"style","filter","inputMode","quality","mode","cut"})N<ComboBox>(k).IsEnabled=!on;
  N<ComboBox>("cut").IsEnabled=!on&&Index("style")!=2;
  items.IsEnabled=!on;
  N<ProgressBar>("progress").IsIndeterminate=on;
  Stats();
 }
 BitmapImage Picture(string file){
  if(!File.Exists(file))return null;
  var im=new BitmapImage();im.BeginInit();im.CacheOption=BitmapCacheOption.OnLoad;im.CreateOptions=BitmapCreateOptions.IgnoreImageCache;
  im.UriSource=new Uri(file);im.EndInit();im.Freeze();return im;
 }
 void ShowClip(){
  Stop();
  var a=Current;
  B("play").IsEnabled=B("source").IsEnabled=seek.IsEnabled=a!=null;
  N<StackPanel>("empty").Visibility=a==null?Visibility.Visible:Visibility.Collapsed;
  N<Image>("proof").Source=N<Image>("poster").Source=null;
  var jumps=N<StackPanel>("jumps");
  jumps.Children.Clear();
  var panel=N<Border>("gradePanel");
  panel.Visibility=a!=null&&a.highlight.HasValue?Visibility.Visible:Visibility.Collapsed;
  if(a!=null&&a.highlight.HasValue){
   Text("grade").Text=Lang.T("精彩度 ")+a.highlight.Value+"/100";
   var detail=new List<string>{Lang.T("爆头估计 ")+a.headshots,Lang.T("快速连杀 ")+a.fast_kills};
   if(a.min_hp.HasValue)detail.Add(Lang.T("击杀前最低血量 ")+a.min_hp.Value);
   if(a.solo_vs>=2)detail.Add(Lang.T("残局估计 1 对 ")+a.solo_vs);
   panel.ToolTip=String.Join("   ·   ",detail)+"\n"+Lang.T("仅供挑片参考，不影响击杀判定或导出顺序");
  }
  if(a==null){Text("heading").Text=Lang.T("片段预览");Text("filename").Text=Text("notice").Text="";Text("clock").Text="00:00 / 00:00";Text("proofLabel").Text=Lang.T("逐杀证据");return;}
  playingCuts=Cuts(a);seek.Maximum=Math.Max(.01,playingCuts.Sum(c=>c[1]-c[0]));seek.Value=0;Clock();
  if(a.events!=null&&a.events.Length>1){
   jumps.Children.Add(new TextBlock{Text=Lang.T("跳到击杀"),VerticalAlignment=VerticalAlignment.Center,FontSize=12,Foreground=Brushes.SlateGray});
   for(int i=0;i<Math.Min(9,a.events.Length);i++){
    int index=i;
    var ev=a.events[i];
    var b=new Button{Content=(i+1).ToString(),FontSize=12,Padding=new Thickness(9,3,9,3),
     Margin=new Thickness(5,0,0,0),ToolTip=Lang.T("按 ")+(i+1)+Lang.T(" 预览   ")+Time(ev.time)+"    "+ev.victim};
    b.Click+=(sender,args)=>Jump(index);
    jumps.Children.Add(b);
   }
  }
  Text("heading").Text=a.Label+"    "+a.player+"     ·     "+a.id;
  Text("proofLabel").Text=a.live?Lang.T("实录证据    /    时间  ·  击杀者  ·  击杀栏"):Lang.T("回放证据    /    时间  ·  当前视角  ·  击杀栏");
  Text("filename").Text=Path.GetFileName(a.source)+"    /    "+a.RoundLabel+a.first_tc+"  —  "+a.last_tc;
  var note=a.events!=null&&a.events.Any(ev=>ev.ability_time.HasValue||(Index("cut")!=2&&ev.ability_after.HasValue))?Lang.T("已保留大招交火，不额外计杀")+"    ":"";
  Text("notice").Text=note+String.Join("    ",a.flags.Select(Lang.Flag))+"   "+a.Opinion;Text("notice").ToolTip=Text("notice").Text;
  try{N<Image>("poster").Source=Picture(Path.Combine(work,a.thumbnail));N<Image>("proof").Source=Picture(Path.Combine(work,a.evidence));}
  catch(Exception e){Status(e.Message);}
 }
 double SeekPoint(double point){
  double offset=0;
  foreach(var span in playingCuts){
   if(point>=span[0]&&point<=span[1])return offset+Math.Max(0,point-1.5-span[0]);
   offset+=span[1]-span[0];
  }
  return -1;
 }
 void Jump(int n){
  if(busy||Current==null||Current.events==null||n>=Current.events.Length)return;
  var ev=Current.events[n];
  double t=SeekPoint(ev.ability_time??ev.time);
  if(t<0){Status(Lang.T("当前预览范围没有覆盖此击杀，请切换到首末杀连续"));return;}
  seek.Value=t;
  if(!playing)Play();
 }
 void Pause(){playing=false;if(movie.Source!=null)movie.Pause();B("play").Content=Lang.T("播放片段");}
 void Stop(){Pause();loading=false;movie.Close();movie.Source=null;N<Image>("poster").Visibility=Visibility.Visible;}
 void Play(){
  if(Current==null)return;
  if(playing){Pause();return;}
  if(seek.Value>=seek.Maximum-.1)seek.Value=0;
  playing=true;B("play").Content=Lang.T("暂停");
  if(movie.Source==null){loading=true;movie.Source=new Uri(Current.source);movie.Pause();}
  else if(!loading)movie.Play();
 }
 void Clock(){Text("clock").Text=Time(seek.Value)+" / "+Time(seek.Maximum);}
 int ticks;
 void Tick(){
  if(!busy&&dirty)SaveDraft();
  if(playing&&!loading&&movie.Source!=null){
   double pos=movie.Position.TotalSeconds, elapsed=0;
   foreach(var part in playingCuts){
    if(pos<part[0]){movie.Position=TimeSpan.FromSeconds(part[0]);break;}
    elapsed+=Math.Min(part[1],pos)-part[0];if(pos<part[1])break;
   }
   ticking=true;seek.Value=elapsed;ticking=false;if(pos>=playingCuts.Last()[1])Pause();
  }
  if(busy&&++ticks%5==0&&progressPath!=null&&File.Exists(progressPath)){
   try{using(var f=new FileStream(progressPath,FileMode.Open,FileAccess.Read,FileShare.ReadWrite))
   using(var reader=new StreamReader(f)){
    var v=reader.ReadToEnd().Split('\n').LastOrDefault(s=>s.StartsWith("out_time_us="));long us;
    if(v!=null&&long.TryParse(v.Substring(12),out us)){
     var p=N<ProgressBar>("progress");p.IsIndeterminate=false;p.Value=100*us/1000000/Math.Max(1,expected);
     Status(Lang.T("正在从原片导出   ")+Time(us/1000000.0)+" / "+Time(expected)+"    "+output);
    }
   }}catch(IOException){}
  }
 }
 string Q(string v){if(v.Contains("\""))throw new Exception(Lang.T("无效参数"));return "\""+(v.EndsWith("\\")?v+"\\":v)+"\"";}
 async Task Run(string folder,string args,string apiKey=null){
  var info=new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -X utf8 -u highlights.py --work "+Q(folder)+" "+args);
  info.EnvironmentVariables["VALCUT_LANG"]=Lang.Code;
  info.EnvironmentVariables["VALCUT_PROJECTS"]=ProjectRoot;
  info.CreateNoWindow=true;info.UseShellExecute=false;info.WorkingDirectory=root;
  info.RedirectStandardOutput=info.RedirectStandardError=true;info.StandardOutputEncoding=info.StandardErrorEncoding=Encoding.UTF8;
  if(!String.IsNullOrEmpty(apiKey))info.EnvironmentVariables["GEMINI_API_KEY"]=apiKey;
  bool canCancel=args.StartsWith("scan ")||args.StartsWith("verify ")||args.StartsWith("montage")||args.StartsWith("director ")||args.StartsWith("reference ");
  if(canCancel){
   cancelPath=Path.Combine(home,".stop-"+Guid.NewGuid().ToString("N"));
   info.EnvironmentVariables["POV_STUDIO_CANCEL"]=cancelPath;
   B("cancel").Visibility=Visibility.Visible;B("cancel").IsEnabled=true;
  }
  lastError="";
  string task=args.Split(' ')[0],result="failed";
  var elapsed=Stopwatch.StartNew();
  try{
  using(var p=new Process{StartInfo=info}){
   p.OutputDataReceived+=(s,e)=>{if(e.Data!=null)w.Dispatcher.BeginInvoke(new Action(()=>Status(e.Data)));};
   p.Start();p.BeginOutputReadLine();
   var errors=p.StandardError.ReadToEndAsync();
   await Task.Run(()=>p.WaitForExit());
   lastError=(await errors).Trim();
   if(p.ExitCode!=0&&canCancel&&File.Exists(cancelPath)){result="cancelled";throw new OperationCanceledException();}
   result=p.ExitCode==0?"OK":"exit "+p.ExitCode;
   if(p.ExitCode!=0)throw new Exception(lastError==""?Lang.T("任务未完成，请检查项目路径和依赖。"):lastError);
  }
  }finally{
   LogTask(task,result,elapsed.Elapsed.TotalSeconds);
   if(canCancel){
    B("cancel").Visibility=Visibility.Collapsed;
    if(File.Exists(cancelPath))try{File.Delete(cancelPath);}catch(IOException){}
    cancelPath=null;
   }
  }
 }
 string ScanDirectory(string source){
  var folder=Directory.CreateDirectory(ProjectRoot);
  foreach(var dir in folder.GetDirectories().OrderByDescending(d=>d.Name)){
   string saved=Path.Combine(dir.FullName,"source.txt");
   if(File.Exists(saved)&&!File.Exists(Path.Combine(dir.FullName,"candidates.json"))&&
      !File.Exists(Path.Combine(dir.FullName,"approved.json"))&&
      String.Equals(File.ReadAllText(saved),source,StringComparison.OrdinalIgnoreCase))return dir.FullName;
  }
  string path=folder.CreateSubdirectory(DateTime.Now.ToString("yyyyMMdd-HHmmss-fff")).FullName;
  File.WriteAllText(Path.Combine(path,"source.txt"),source);
  return path;
 }
 async void Scan(bool mix=false){
  if(busy||!inLibrary)return;
  var paths=SelectedMedia();
  if(paths.Length==0){Status(Lang.T("请先在素材箱勾选录像"));return;}
  string missing=paths.FirstOrDefault(p=>!File.Exists(p));
  if(missing!=null){Status(Lang.T("文件缺失，请取消勾选或重新添加  ")+missing);return;}
  bool ready=false;
  SaveDraft();Stop();SetBusy(true);
  Status(String.Format(Lang.T("正在本机识别 {0} 段录像…"),paths.Length));
  try{
   var player=N<TextBox>("player").Text.Trim();
   string input=new[]{"auto","replay","live"}[Index("inputMode")];
   var dir=ScanDirectory(json.Serialize(new{paths=paths,input=input,player=player}));
   var manifest=Path.Combine(dir,"sources.json");
   File.WriteAllText(manifest,json.Serialize(paths));
   await Run(dir,"scan --sources-file "+Q(manifest)+" --input-mode "+input+(player.Length>0?" --player "+Q(player):""));
   Load(dir,false);
   if(work==dir&&rows.Count>0){
    Choose(true);
    ready=true;
    SaveDraft();
    var stats=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(work,"last-run.json")));
    Status(String.Format(Lang.T("识别完成 · {0} 段录像 · {1:F1} 秒 · 预选 {2} 组，请核对后确认导出"),paths.Length,Convert.ToDouble(stats["elapsed_seconds"]),rows.Count(a=>a.Pick)));
   }
  }
  catch(OperationCanceledException){Status(Lang.T("识别已停止，重新开始可复用已完成的缓存。"));}
  catch(Exception e){Error(e);}finally{SetBusy(false);}
  if(ready&&mix)ShowMontage(null);
 }
 async void Verify(){
  bool flash=backend==2;
  if(!flash && (backend==1 || !customModel) && !IsReady(backend==1?"gemma":"qwen")){
   Status(Lang.T("先下载所选模型才能复核，或直接查看证据并导出。"));ShowModels();return;
  }
  string args=flash?"--flash ":backend==1?"--local gemma ":"";
  if(focusReview)args+="--focus ";
  if(!flash&&Keyboard.Modifiers.HasFlag(ModifierKeys.Shift))args+="--force ";
  string key=null;
  if(flash&&String.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("GEMINI_API_KEY"))){
   var dialog=new Window{Title="Gemini Flash",Owner=w,SizeToContent=SizeToContent.WidthAndHeight,ResizeMode=ResizeMode.NoResize,WindowStartupLocation=WindowStartupLocation.CenterOwner};
   var panel=new StackPanel{Margin=new Thickness(22),Width=390};dialog.Content=panel;
   panel.Children.Add(new TextBlock{Text=Lang.T("输入 Gemini API 密钥，仅用于本次复核，不写入文件。"),TextWrapping=TextWrapping.Wrap});
   var field=new PasswordBox{Margin=new Thickness(0,12,0,12),Padding=new Thickness(7)};panel.Children.Add(field);
   var button=new Button{Content=Lang.T("继续"),Padding=new Thickness(10),IsDefault=true};
   button.Click+=(s,e)=>dialog.DialogResult=true;panel.Children.Add(button);
   if(dialog.ShowDialog()!=true||String.IsNullOrWhiteSpace(field.Password))return;
   key=field.Password;field.Clear();
  }
  if(flash&&MessageBox.Show(w,Lang.T("将已选候选的证据条和少量帧发送给 Google Gemini，可能产生费用。不会发送整段或音轨。继续吗？"),"Flash API",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
  SetBusy(true);Status(Lang.T("正在复核已选片段"));
  try{
   await Run(work,"verify "+args+"--ids "+String.Join(" ",rows.Where(a=>a.Pick).Select(a=>Q(a.id))),key);
   Load(work,true);
   var stats=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(work,"last-verify.json")));
   Status(stats["name"]+Lang.T("    新读 ")+stats["processed"]+Lang.T(" 组    复用 ")+stats["cached"]+Lang.T(" 组    跳过 ")+stats["skipped"]+Lang.T(" 组    耗时 ")+stats["elapsed_seconds"]+Lang.T(" 秒"));
  }
  catch(OperationCanceledException){Load(work,true);Status(Lang.T("复核已停止。已完成的复核结果已保留。"));}
  catch(Exception e){Load(work,true);Error(e);}finally{SetBusy(false);}
 }
 async void Export(){
  var dialog=new SaveFileDialog{InitialDirectory=Directory.Exists(ExportRoot)?ExportRoot:"",Title=Lang.T("确认选片并保存成片"),FileName="VALCUT-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".mp4",Filter="MP4|*.mp4"};
  if(dialog.ShowDialog()!=true)return;
  if(File.Exists(dialog.FileName)){Status(Lang.T("为保护已有视频，请指定新文件名。"));return;}
  bool both=Index("mode")==2;
  string second=Path.ChangeExtension(dialog.FileName,null)+Lang.T("-多杀.mp4");
  if(both&&File.Exists(second)){Status(Lang.T("多杀版文件已存在，请更换文件名"));return;}
  SaveDraft();Stop();SetBusy(true);output=dialog.FileName;Status(Lang.T("正在校验选片和原始录像…"));
  try{
   foreach(var mode in both?new[]{"every","multi"}:new[]{Index("mode")==0?"multi":"every"}){
   var chosen=rows.Where(a=>a.Pick&&(mode=="every"||Multi(a))).ToList();
   var ids=chosen.Select(a=>Q(a.id));
   if(both&&mode=="multi")output=second;
   string opts=" --mode "+mode+" --cut "+new[]{"smart","continuous","classic"}[Index("cut")]+" --quality "+new[]{"compact","standard","high"}[Index("quality")];
   await Run(work,"approve --style "+new[]{"clean","vertical","recap"}[Index("style")]+opts+" --ids "+String.Join(" ",ids));
   expected=chosen.Sum(a=>Cuts(a).Sum(pair=>pair[1]-pair[0]));
   progressPath=Path.ChangeExtension(output,".progress.txt");Status(Lang.T("正在启动编码器…"));
   await Run(work,"render "+Q(output));
   progressPath=null;
   }
   Status(both?Lang.T("双版本已保存   ")+dialog.FileName+"    "+second:Lang.T("成片已保存   ")+output);N<ProgressBar>("progress").Value=100;
  }catch(Exception e){Error(e);}finally{progressPath=null;SetBusy(false);}
 }
 static bool testMode;
 void Test(string dest){
  TestLanguageSwitch();
  w.Measure(new Size(w.Width,w.Height));w.Arrange(new Rect(0,0,w.Width,w.Height));w.UpdateLayout();
  var rootElement=(FrameworkElement)w.Content;
  rootElement.Measure(new Size(1240,810));rootElement.Arrange(new Rect(0,0,1240,810));rootElement.UpdateLayout();
  if(rows.Count>0){
   N<ComboBox>("mode").SelectedIndex=1; Choose(true);
   foreach(var a in rows.Where(r=>r.Pick&&r.events!=null)){
    playingCuts=Cuts(a);
    foreach(var ev in a.events){
     double t=SeekPoint(ev.time);
     if(t<0||SourceTime(t)>ev.time+.01||SourceTime(t)<ev.time-1.51)throw new Exception("Invalid seek to "+a.id);
    }
   }
   if(rows.Any(a=>a.Pick&&!a.eligible))throw new Exception("Invalid selection");
   var snapshot=rows.Where(a=>a.Pick).Select(a=>a.id).ToArray();
   N<ComboBox>("filter").SelectedIndex=8;
   var ranks=items.Items.Cast<Clip>().Select(c=>c.highlight??-1).ToArray();
   if(!ranks.SequenceEqual(ranks.OrderByDescending(p=>p)))throw new Exception("Rating order");
   N<ComboBox>("filter").SelectedIndex=0;
   foreach(var cut in new[]{2,1,0}){
    N<ComboBox>("cut").SelectedIndex=cut;
    foreach(var a in rows.Where(c=>c.Pick&&c.events!=null)){
     var spans=Cuts(a);
     if(cut==1&&spans.Length!=1)throw new Exception("Continuous");
     if(cut==2&&a.classic_cuts!=null&&spans!=a.classic_cuts)throw new Exception("Classic");
     if(cut==0&&a.cuts!=null&&spans!=a.cuts)throw new Exception("Adaptive");
     if(a.events.Any(e=>!spans.Any(pair=>pair[0]<=(e.ability_time??e.time)&&pair[1]>=(e.seen??e.time))))throw new Exception("Missing event");
    }
   }
   if(!snapshot.SequenceEqual(rows.Where(c=>c.Pick).Select(c=>c.id)))throw new Exception("Selection changed");
   ShowMontage(dest+".montage.png");
   File.WriteAllText(dest+".every.txt",Text("picked").Text);
   N<ComboBox>("mode").SelectedIndex=2;
   if(B("export").IsEnabled!=rows.Any(a=>a.Pick&&Multi(a)))throw new Exception("Invalid dual export state");
   File.WriteAllText(dest+".both.txt",Text("picked").Text);
   N<ComboBox>("mode").SelectedIndex=0; Choose(true);
   if(rows.Any(a=>a.Pick&&(!a.eligible||a.kills<3||String.IsNullOrEmpty(a.score))))throw new Exception("Invalid selection");
   items.SelectedItem=rows.FirstOrDefault(a=>a.kills==5)??rows[0];
   rootElement.UpdateLayout();
  }
  var bmp=new RenderTargetBitmap(1240,810,96,96,PixelFormats.Pbgra32);bmp.Render(rootElement);
  var encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(bmp));using(var stream=File.Create(dest))encoder.Save(stream);
  File.WriteAllText(dest+".txt",Text("picked").Text+"  "+Text("heading").Text);
 }
 [STAThread] static int Main(string[] args){
  if(args.Length==1&&args[0]=="--check-versions"){
   try{
    var app=new Application();
    Lang.CheckVersions(AppDomain.CurrentDomain.BaseDirectory);
    return 0;
   }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
  }
  testMode=args.Length==2&&args[0]=="--selftest";
  try{
   var app=new Application();var ui=new Studio();
   if(testMode){ui.Test(args[1]);ui.TestModels(args[1]+".models.png");}else app.Run(ui.w);return 0;
  }catch(Exception ex){
    if(testMode)File.WriteAllText(args[1]+".error",ex.ToString());else MessageBox.Show(ex.Message,"VALCUT");
    return 1;
  }
 }
}
