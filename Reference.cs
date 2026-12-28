using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Markup;
using System.Windows.Media;
using Microsoft.Win32;

partial class Studio {
 public class ReferenceStyle {
  public int version {get;set;} public int shots {get;set;} public int flash {get;set;} public int blur {get;set;}
  public double seconds {get;set;} public double hold {get;set;} public double median {get;set;} public double light {get;set;} public double saturation {get;set;} public double mono {get;set;} public double coverage {get;set;}
  public double? attack {get;set;} public double? slow {get;set;} public double? fast {get;set;}
  public double[] thirds {get;set;}
  public int Effect(){return flash>0&&flash*4>=shots-1?2:blur>0&&blur*5>=shots-1?4:3;}
  public int Speed(){return coverage<25||!slow.HasValue?-1:fast>=5?2:slow>=3?1:0;}
 }
 partial class MixWindow {
  ReferenceStyle activeStyle;
  void ReferenceDialog(){
   if(running)return;
   Play(false);
   studio.ShowReference(ui,activeStyle,style=>{
    activeRecipe=null;activeStyle=style;
    if(style!=null){
     updating=true;
     try{
      Box("fx").SelectedIndex=style.Effect();
      if(style.Speed()>=0)Box("speed").SelectedIndex=style.Speed();
      if(style.attack>=35)Box("mix").SelectedIndex=3;
     }finally{updating=false;}
    }
    Change(list.SelectedIndex);
   },activeRecipe,AdoptRecipe);
  }
 }
 void ShowReference(Window owner,ReferenceStyle initial,Action<ReferenceStyle> apply,Recipe recipe=null,Action<Recipe> adopt=null){
  try{ReferencePicker(owner,initial,apply,recipe,adopt);}catch(Exception ex){Error(ex);}
 }
 void ReferencePicker(Window owner,ReferenceStyle initial,Action<ReferenceStyle> apply,Recipe recipe,Action<Recipe> adopt){
  Window dialog;
  using(var input=File.OpenRead(Path.Combine(root,"Reference.xaml")))dialog=(Window)XamlReader.Load(input);
  dialog.Owner=owner;dialog.MaxHeight=SystemParameters.WorkArea.Height;Lang.Bind(dialog)();
  dialog.Title="VALCUT   ·   "+Lang.T("参考风格");
  Func<string,Button> button=id=>(Button)dialog.FindName(id);
  Func<string,TextBlock> label=id=>(TextBlock)dialog.FindName(id);
  var folder=Path.Combine(home,"styles");
  Directory.CreateDirectory(folder);
  var cache=Path.Combine(home,"reference");
  Directory.CreateDirectory(cache);
  var chart=(UniformGrid)dialog.FindName("chart");
  var info=label("info");
  var run=button("run");
  string video=null;
  string[] sources=new string[0];
  bool working=false;
  ReferenceStyle selected=null;
  var hint=Lang.T("切点和转场为估计。模板仅含数字，颜色只作参考。保存时可自定文件名。");
  var unknown=Lang.T("未知");
  Func<double?,string> pct=v=>v.HasValue?v.Value.ToString("0.#")+"%":unknown;
  Action<ReferenceStyle,string> display=(s,name)=>{
   selected=s;label("name").Text=name;chart.Children.Clear();
   button("apply").IsEnabled=button("save").IsEnabled=s!=null;
   label("stats").Text=label("advice").Text="";
   info.Text=hint;
   string[] titles={"前段","中段","后段"};
   for(int i=0;i<3;i++){
    var panel=new StackPanel();
    panel.Children.Add(new TextBlock{Text=Lang.T(titles[i]),Foreground=Brushes.LightSteelBlue});
    panel.Children.Add(new TextBlock{Text=s==null?"—":s.thirds[i].ToString("0.##")+" s",FontSize=24,FontWeight=FontWeights.Bold,Margin=new Thickness(0,4,0,4)});
    var scale=new Border{Height=4,CornerRadius=new CornerRadius(2),Background=new SolidColorBrush(Color.FromRgb(102,225,192)),HorizontalAlignment=HorizontalAlignment.Left};
    if(s!=null)scale.Width=144*s.thirds[i]/s.thirds.Max();
    else scale.Width=0;
    panel.Children.Add(scale);
    chart.Children.Add(new Border{Background=new SolidColorBrush(Color.FromRgb(28,43,55)),Margin=new Thickness(0,0,6,0),CornerRadius=new CornerRadius(7),Padding=new Thickness(14,7,8,7),Child=panel});
   }
   if(s==null){label("stats").Text=Lang.T("选择参考片后点击分析，或打开已保存的模板。");return;}
   label("stats").Text=String.Format(Lang.T("{0} 秒   ·   约 {1} 个镜头   ·   中位 {2} 秒   ·   片尾静止约 {3} 秒"),s.seconds,s.shots,s.median,s.hold)+"\n"+
    String.Format(Lang.T("直切 {0}   /   模糊 {1}   /   暗场 {2}      切点靠近声音瞬态 {3}"),s.shots-1-s.blur-s.flash,s.blur,s.flash,pct(s.attack))+"\n"+
    String.Format(Lang.T("亮度 {0}    饱和度 {1}    低彩画面 {2}"),pct(s.light),pct(s.saturation),pct(s.mono))+"\n"+
    String.Format(Lang.T("原片匹配 {0}    在匹配区间内，慢放 {1}    提速 {2}"),pct(s.coverage),pct(s.slow),pct(s.fast));
   string effect=Lang.T(s.Effect()==4?"跟随镜头运动":s.Effect()==2?"淡黑":"硬切");
   string speed=Lang.T(s.Speed()==2?"智能变速 · 慢放与转点":s.Speed()==1?"末杀慢放":s.Speed()==0?"原速":"沿用当前变速");
   label("advice").Text=Lang.T("按三段节奏调整交火前后留白，保留手动切点和回合内节奏模式。")+"\n"+effect+"   ·   "+speed+
    (s.attack>=35?"   ·   "+Lang.T("高潮对位 + 配乐避让"):"");
  };
  Recipe combination=null;
  bool composed=false;
  Action<string> combine=path=>{
   if(working)return;
   OpenMixer(dialog,recipe,adopt==null?null:(Action<Recipe>)(r=>{
    combination=r;composed=true;dialog.DialogResult=true;
   }),path);
  };
  button("combine").Click+=(s,e)=>{
   try{
    string file=null;
    if(selected!=null){
     file=Path.Combine(cache,"active-style.json");File.WriteAllText(file,json.Serialize(selected));
    }
    combine(file);
   }catch(Exception ex){info.Text=ex.Message;}
  };
  button("detach").Visibility=initial==null&&recipe==null?Visibility.Collapsed:Visibility.Visible;
  button("detach").Click+=(s,e)=>{selected=null;dialog.DialogResult=true;};
  button("apply").Visibility=apply==null?Visibility.Collapsed:Visibility.Visible;
  button("apply").Click+=(s,e)=>dialog.DialogResult=true;
  display(initial,Lang.T(initial==null?"镜头节奏估计":"已采用的参考风格"));
  Action changed=()=>{
   label("movie").Text=video==null?Lang.T("成片只用于分析，不会进入素材箱"):Path.GetFileName(video);
   label("movie").ToolTip=video;
   label("sources").Text=sources.Length==0?Lang.T("可选。只有原片匹配成功后才估算变速比例。"):String.Format(Lang.T("已选择 {0} 条对应原片"),sources.Length);
   label("sources").ToolTip=String.Join("\n",sources);
   run.IsEnabled=video!=null;
   display(null,Lang.T("镜头节奏估计"));
  };
  button("pick").Click+=(s,e)=>{
   var file=new OpenFileDialog{Filter="Video|*.mp4;*.webm"};
   if(file.ShowDialog(dialog)==true){video=file.FileName;sources=new string[0];changed();}
  };
  button("originals").Click+=(s,e)=>{
   var files=new OpenFileDialog{Multiselect=true,Filter="Video|*.mp4;*.webm"};
   if(files.ShowDialog(dialog)==true){sources=files.FileNames;changed();}
  };
  button("reset").Click+=(s,e)=>{sources=new string[0];changed();};
  button("save").Click+=(s,e)=>{
   var file=new SaveFileDialog{InitialDirectory=folder,Filter="VALCUT|*.json",FileName="VALCUT-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".json"};
   try{
    if(file.ShowDialog(dialog)==true){
     if(!file.FileName.EndsWith(".json",StringComparison.OrdinalIgnoreCase)||File.Exists(file.FileName))
      throw new Exception(Lang.T("请为模板选择新的 JSON 文件名"));
     using(var output=new FileStream(file.FileName,FileMode.CreateNew,FileAccess.Write))
     using(var writer=new StreamWriter(output))writer.Write(json.Serialize(selected));
     info.Text=Lang.T("已保存模板   ")+file.FileName;
    }
   }catch(Exception ex){info.Text=ex.Message;}
  };
  dialog.Closing+=(s,e)=>{if(working)e.Cancel=true;};
  RoutedEventHandler launch=async(s,e)=>{
   if(working){B("cancel").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));return;}
   string template=null;
   if(s==button("load")){
    var file=new OpenFileDialog{InitialDirectory=folder,Filter="VALCUT|*.json"};
    if(file.ShowDialog(dialog)!=true)return;
    template=file.FileName;
    video=null;sources=new string[0];changed();
   }
   bool isRecipe=false;
   working=true;SetBusy(true);
   display(null,Lang.T("镜头节奏估计"));
   ((Border)dialog.FindName("inputs")).IsEnabled=button("detach").IsEnabled=button("load").IsEnabled=false;
   run.Content=Lang.T("停止任务");run.IsEnabled=true;
   ((ProgressBar)dialog.FindName("progress")).Visibility=Visibility.Visible;
   info.Text=Lang.T("正在本机读取风格和镜头节奏…");
   try{
    string args=template!=null?"--template "+Q(template):"--video "+Q(video)+String.Concat(sources.Select(f=>" --original "+Q(f)));
    await Run(cache,"reference "+args);
    var result=json.Deserialize<ReferenceStyle>(File.ReadAllText(Path.Combine(cache,"reference.style.json")));
    isRecipe=result.version==2;
    if(!isRecipe)display(result,Path.GetFileNameWithoutExtension(template??video));
   }catch(OperationCanceledException){info.Text=Lang.T("已停止分析");}
    catch(Exception ex){info.Text=ex.Message;}
   finally{
    ((Border)dialog.FindName("inputs")).IsEnabled=button("detach").IsEnabled=button("load").IsEnabled=true;
    ((ProgressBar)dialog.FindName("progress")).Visibility=Visibility.Hidden;
    run.Content=Lang.T("分析参考片");run.IsEnabled=video!=null;working=false;SetBusy(false);
   }
   if(isRecipe)combine(template);
  };
  run.Click+=launch;button("load").Click+=launch;
  if(dialog.ShowDialog()==true){if(composed)adopt(combination);else if(apply!=null)apply(selected);}
 }
}
