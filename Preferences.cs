using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Forms=System.Windows.Forms;

public class Preferences {
 public string projects {get;set;}
 public string exports {get;set;}
 public bool logging {get;set;}
 public int localModel {get;set;}
 public bool focus {get;set;}
 public Preferences(){logging=true;}
}
partial class Studio {
 Preferences prefs=new Preferences();
 int backend;
 bool focusReview;
 string PrefsFile {get{return Path.Combine(home,"preferences.json");}}
 string ProjectRoot {get{return String.IsNullOrWhiteSpace(prefs.projects)?Path.Combine(home,"projects"):prefs.projects;}}
 string ExportRoot {get{return String.IsNullOrWhiteSpace(prefs.exports)?Environment.GetFolderPath(Environment.SpecialFolder.MyVideos):prefs.exports;}}
 string LogDir {get{return Path.Combine(home,"logs");}}
 string LogFile {get{return Path.Combine(LogDir,"tasks.log");}}
 void ReadPreferences(){
  try{
   if(File.Exists(PrefsFile))prefs=json.Deserialize<Preferences>(File.ReadAllText(PrefsFile))??new Preferences();
   backend=prefs.localModel==1?1:0;
   focusReview=prefs.focus;
  }catch(Exception ex){Status(Lang.T("无法读取设置  ")+ex.Message);}
 }
 void SavePreferences(){
  if(backend<2)prefs.localModel=backend;
  prefs.focus=focusReview;
  try{WriteLocal(PrefsFile,prefs);}catch(Exception ex){Error(ex);}
 }
 // Store task names and exit status only. Never log commands, stderr, paths or credentials.
 void LogTask(string task,string outcome,double seconds){
  if(testMode||!prefs.logging)return;
  try{
   Directory.CreateDirectory(LogDir);
   var f=new FileInfo(LogFile);
   if(f.Exists&&f.Length>524288){
    string old=LogFile+".1";
    if(File.Exists(old))File.Replace(LogFile,old,null);else File.Move(LogFile,old);
   }
   File.AppendAllText(LogFile,String.Format("{0:yyyy-MM-dd HH:mm:ss}   {1,-9} {2,-12} {3:F1} s{4}",DateTime.Now,task,outcome,seconds,Environment.NewLine));
  }catch(IOException){}catch(UnauthorizedAccessException){}
 }
 void FolderSetting(string id,string path){
  var block=M<TextBlock>(id+"Path");
  block.Text=path;
  block.ToolTip=path;
 }
 void UpdateFolders(){
  FolderSetting("project",ProjectRoot);
  FolderSetting("export",ExportRoot);
  FolderSetting("store",store);
 }
 void BrowseFolder(string path){
  try{Directory.CreateDirectory(path);Open(path);}catch(Exception ex){Error(ex);}
 }
 void PickFolder(bool project){
  using(var picker=new Forms.FolderBrowserDialog{
   Description=project?Lang.T("项目与缓存"):Lang.T("默认导出位置"),
   SelectedPath=project?ProjectRoot:ExportRoot}){
   if(picker.ShowDialog()!=Forms.DialogResult.OK)return;
   try{
    string path=Path.GetFullPath(picker.SelectedPath);
    using(var probe=new FileStream(Path.Combine(path,".valcut-"+Guid.NewGuid().ToString("N")),FileMode.CreateNew,FileAccess.Write,FileShare.None,1,FileOptions.DeleteOnClose)){}
    if(project)prefs.projects=path;else prefs.exports=path;
    SavePreferences();UpdateFolders();
   }catch(Exception ex){Error(ex);}
  }
 }
 void InitPreferences(){
  var version=typeof(Studio).Assembly.GetName().Version;
  M<TextBlock>("version").Text="VALCUT    v"+(version.ToString(3)=="1.7.2"?"1.72":version.ToString(3))+"    /    Windows x64";
  var note=M<TextBlock>("settingsNote");
  var tabs=M<TabControl>("prefsTabs");
  string modelNote=note.Text;
  tabs.SelectionChanged+=(s,e)=>{
   if(e.OriginalSource==tabs)note.Text=tabs.SelectedIndex==0?modelNote:tabs.SelectedIndex==3?Lang.T("安装前请保存工作。更新不会移动已有项目或模型。"):Lang.T("设置自动保存在本机。");
  };
  var engine=M<ComboBox>("backend");
  if(customModel)((ComboBoxItem)engine.Items[0]).Content=Lang.T("配置的本地模型");
  engine.SelectedIndex=backend;
  engine.SelectionChanged+=(s,e)=>{backend=engine.SelectedIndex;SavePreferences();RefreshMedia();};
  M<CheckBox>("focusReview").IsChecked=focusReview;
  M<CheckBox>("focusReview").Click+=(s,e)=>{focusReview=M<CheckBox>("focusReview").IsChecked==true;SavePreferences();};
  M<CheckBox>("logging").IsChecked=prefs.logging;
  M<CheckBox>("logging").Click+=(s,e)=>{prefs.logging=M<CheckBox>("logging").IsChecked==true;SavePreferences();};
  M<Button>("logOpen").Click+=(s,e)=>BrowseFolder(LogDir);
  M<Button>("projectOpen").Click+=(s,e)=>BrowseFolder(ProjectRoot);
  M<Button>("exportOpen").Click+=(s,e)=>BrowseFolder(ExportRoot);
  M<Button>("storeOpen").Click+=(s,e)=>BrowseFolder(store);
  M<Button>("homeOpen").Click+=(s,e)=>BrowseFolder(home);
  M<Button>("projectChange").Click+=(s,e)=>PickFolder(true);
  M<Button>("exportChange").Click+=(s,e)=>PickFolder(false);
  M<Button>("storeChange").Click+=(s,e)=>M<Button>("location").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
  UpdateFolders();
  try{
   var log=M<TextBox>("logView");
   log.Text=File.Exists(LogFile)?String.Join(Environment.NewLine,File.ReadLines(LogFile).Reverse().Take(150)):Lang.T("暂无任务记录");
  }catch(Exception ex){M<TextBox>("logView").Text=ex.Message;}
 }
}
