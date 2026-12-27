using System;
using System.IO;
using System.Linq;
using System.ComponentModel;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;
using Forms=System.Windows.Forms;

public class Recording : INotifyPropertyChanged {
 public string FilePath {get;set;}
 public event PropertyChangedEventHandler PropertyChanged;
 [ScriptIgnore] public Action Changed;
 bool pick;
 public bool Pick {get{return pick;}set{
  if(pick==value)return;
  pick=value;
  if(PropertyChanged!=null)PropertyChanged(this,new PropertyChangedEventArgs("Pick"));
  if(Changed!=null)Changed();
 }}
 [ScriptIgnore] public string Name {get{return Path.GetFileName(FilePath);}}
 [ScriptIgnore] public string Folder {get{return Path.GetDirectoryName(FilePath);}}
 [ScriptIgnore] public string Preview {get{return Lang.T("查看原片");}}
 [ScriptIgnore] public string Size {get{
  try{
   var n=new FileInfo(FilePath).Length;
   return n>=1073741824?(n/1073741824.0).ToString("0.00")+" GB":(n/1048576.0).ToString("0.0")+" MB";
  }catch{return Lang.T("文件缺失");}
 }}
}

partial class Studio {
 List<Recording> bin=new List<Recording>();
 bool inLibrary=true,changingBin;
 Draft reviewState;
 string BinPath {get{return Path.Combine(home,"library.json");}}
 static bool IsVideo(string path){
  string ext=Path.GetExtension(path).ToLowerInvariant();
  return ext==".mp4"||ext==".webm";
 }
 static IEnumerable<string> ExpandSource(string source){
  if(!Directory.Exists(source)){
   if(IsVideo(source)&&File.Exists(source))yield return Path.GetFullPath(source);
   yield break;
  }
  var files=Directory.GetFiles(source).Where(IsVideo).OrderBy(p=>p,StringComparer.OrdinalIgnoreCase).ToArray();
  var names=new HashSet<string>(files.Select(p=>Path.GetFileNameWithoutExtension(p)),StringComparer.OrdinalIgnoreCase);
  foreach(string f in files){
   var stem=Path.GetFileNameWithoutExtension(f);
   if(new[]{"逐个","逐杀","多杀","-every","-multi"}.Any(s=>
     stem.EndsWith(s,StringComparison.OrdinalIgnoreCase)&&names.Contains(stem.Substring(0,stem.Length-s.Length))))continue;
   yield return Path.GetFullPath(f);
  }
 }
 void WriteLocal(string file,object data){
  if(testMode)return;
  string tmp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
  File.WriteAllText(tmp,json.Serialize(data));
  if(File.Exists(file))File.Replace(tmp,file,null);else File.Move(tmp,file);
 }
 void SetupLibrary(){
  B("libraryTab").Click+=(s,e)=>DisplayLibrary(true);
  B("reviewTab").Click+=(s,e)=>DisplayLibrary(false);
  B("allMedia").Click+=(s,e)=>MarkMedia(true);
  B("noneMedia").Click+=(s,e)=>MarkMedia(false);
  B("removeMedia").Click+=(s,e)=>{bin.RemoveAll(r=>r.Pick);BindMedia();SaveMedia();Status(Lang.T("已从素材箱移除，原片保留"));};
  B("file").Click+=(s,e)=>PickVideos();
  B("addMedia").Click+=(s,e)=>PickVideos();
  B("folder").Click+=(s,e)=>{
   using(var d=new Forms.FolderBrowserDialog{Description=Lang.T("选择包含 MP4 或 WebM 的录像文件夹")})
    if(d.ShowDialog()==Forms.DialogResult.OK)AddMedia(new[]{d.SelectedPath});
  };
  B("open").Click+=(s,e)=>{
   var d=new OpenFileDialog{Filter=Lang.T("审核项目|candidates.json"),InitialDirectory=Directory.Exists(ProjectRoot)?ProjectRoot:home};
   if(d.ShowDialog()==true)Load(Path.GetDirectoryName(d.FileName),false);
  };
  w.Drop+=(s,e)=>{
   if(busy||!e.Data.GetDataPresent(DataFormats.FileDrop))return;
   var paths=(string[])e.Data.GetData(DataFormats.FileDrop);
   if(paths.Length==1&&String.Equals(Path.GetFileName(paths[0]),"candidates.json",StringComparison.OrdinalIgnoreCase))
    Load(Path.GetDirectoryName(paths[0]),false);
   else AddMedia(paths);
  };
  N<ListBox>("media").AddHandler(Button.ClickEvent,new RoutedEventHandler((s,e)=>{
   var button=e.OriginalSource as Button;
   if(button!=null&&button.Tag is string)Open((string)button.Tag);
  }));
  B("scan").Click+=(s,e)=>Scan();
  try{
   if(File.Exists(BinPath)){
    var saved=json.Deserialize<List<Recording>>(File.ReadAllText(BinPath));
    var unique=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    bin=saved.Where(a=>a!=null&&!String.IsNullOrEmpty(a.FilePath)&&Path.IsPathRooted(a.FilePath)&&IsVideo(a.FilePath)&&unique.Add(a.FilePath)).ToList();
   }
  }catch(Exception ex){Status(Lang.T("素材箱读取失败  ")+ex.Message);}
  BindMedia();
 }
 void PickVideos(){
  var d=new OpenFileDialog{Multiselect=true,Filter=Lang.T("录像|*.mp4;*.webm")};
  if(d.ShowDialog(w)==true)AddMedia(d.FileNames);
 }
 void AddMedia(IEnumerable<string> paths){
  if(busy)return;
  try{
   var unique=new HashSet<string>(bin.Select(r=>r.FilePath),StringComparer.OrdinalIgnoreCase);
   var files=paths.SelectMany(ExpandSource).ToList();
   if(files.Count==0){Status(Lang.T("未找到可用的 MP4 或 WebM 录像"));return;}
   int count=bin.Count;
   foreach(string p in files)if(unique.Add(p))bin.Add(new Recording{FilePath=p,Pick=true});
   DisplayLibrary(true);
   BindMedia();
   Status(String.Format(Lang.T("新增 {0} 段，跳过重复 {1} 段。尚未开始识别。"),bin.Count-count,files.Count-(bin.Count-count)));
   SaveMedia();
  }catch(Exception ex){Error(ex);}
 }
 void BindMedia(){
  foreach(var r in bin)r.Changed=SaveMedia;
  N<ListBox>("media").ItemsSource=bin;
  N<ListBox>("media").Items.Refresh();
  RefreshMedia();
 }
 void SaveMedia(){
  if(changingBin)return;
  RefreshMedia();
  try{WriteLocal(BinPath,bin);}catch(Exception ex){Status(Lang.T("素材箱保存失败  ")+ex.Message);}
 }
 void MarkMedia(bool value){
  changingBin=true;
  foreach(var r in bin)r.Pick=value;
  changingBin=false;
  SaveMedia();
 }
 string[] SelectedMedia(){return bin.Where(r=>r.Pick).Select(r=>r.FilePath).ToArray();}
 void RefreshMedia(){
  int count=bin.Count(r=>r.Pick);
  Text("mediaCount").Text=String.Format(Lang.T("已勾选 {0} / {1} 段录像"),count,bin.Count);
  B("scan").IsEnabled=!busy&&count>0;
  B("removeMedia").IsEnabled=B("noneMedia").IsEnabled=!busy&&count>0;
  B("allMedia").IsEnabled=!busy&&count<bin.Count;
  N<StackPanel>("noMedia").Visibility=bin.Count==0?Visibility.Visible:Visibility.Collapsed;
  B("scan").Content=busy&&inLibrary?Lang.T("正在识别…"):Lang.T("开始识别");
  Text("activeModelText").Text=backend==2?"Flash API":backend==1?"Gemma 12B":customModel?Lang.T("配置的本地模型"):"Qwen 8B";
 }
 void DisplayLibrary(bool show){
  if(show&&!inLibrary){
   SaveDraft();Stop();
   reviewState=new Draft{mode=Index("mode"),quality=Index("quality"),style=Index("style"),cut=Index("cut")};
  }
  if(!show&&inLibrary&&reviewState!=null&&rows.Count>0){
   N<ComboBox>("mode").SelectedIndex=reviewState.mode;
   N<ComboBox>("quality").SelectedIndex=reviewState.quality;
   N<ComboBox>("style").SelectedIndex=reviewState.style;
   N<ComboBox>("cut").SelectedIndex=reviewState.cut;
   Refresh();
   reviewState=null;
  }
  inLibrary=show;
  foreach(var id in new[]{"library","libraryActions","reviewPanel","reviewActions"}){
   N<FrameworkElement>(id).Visibility=show==id.StartsWith("library")?Visibility.Visible:Visibility.Collapsed;
  }
  foreach(var id in new[]{"libraryTab","reviewTab"}){
   bool active=show==(id=="libraryTab");
   B(id).Background=new SolidColorBrush(active?Color.FromRgb(8,122,102):Color.FromRgb(232,239,242));
   B(id).Foreground=active?Brushes.White:Brushes.DarkSlateGray;
  }
  RefreshMedia();
 }
}
