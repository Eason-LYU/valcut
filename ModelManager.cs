using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Forms=System.Windows.Forms;

public class ModelSpec{
 public string name {get;set;}
 public string folder {get;set;}
 public object[][] files {get;set;}
}
partial class Studio {
 string home,store,activeModel,stopFile;
 bool customModel;
 Window dialog;
 Dictionary<string,ModelSpec> catalog;
 T M<T>(string name) where T:class {return dialog.FindName(name) as T;}
 void InitData(){
  home=root;
  if(File.Exists(Path.Combine(root,"installed.flag"))){
   home=Environment.GetEnvironmentVariable("POV_STUDIO_HOME");
   if(String.IsNullOrEmpty(home)){
    string parent=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    string legacy=Path.Combine(parent,"POV-Studio");
    home=Directory.Exists(legacy)?legacy:Path.Combine(parent,"VALCUT");
   }
   Directory.CreateDirectory(home);
   if(!File.Exists(Path.Combine(home,"config.json")))File.Copy(Path.Combine(root,"config.json"),Path.Combine(home,"config.json"));
  }
  catalog=json.Deserialize<Dictionary<string,ModelSpec>>(File.ReadAllText(Path.Combine(root,"catalog.json")));
  var saved=Path.Combine(home,"model-location.txt");
  store=File.Exists(saved)?File.ReadAllText(saved).Trim():Path.Combine(home,"models");
 }
 long Bytes(string path){return File.Exists(path)?new FileInfo(path).Length:0;}
 string FileFor(ModelSpec spec,object[] f){return Path.Combine(store,spec.folder,(string)f[0]);}
 bool IsReady(string kind){
  var spec=catalog[kind];
  return spec.files.All(f=>Bytes(FileFor(spec,f))==Convert.ToInt64(f[1]));
 }
 void RefreshModels(){
  M<Button>("checkUpdate").IsEnabled=M<Button>("fetchUpdate").IsEnabled=M<Button>("installUpdate").IsEnabled=activeModel==null&&updating==null;
  foreach(string key in catalog.Keys){
   var spec=catalog[key];
   var button=M<Button>(key);
   long bytes=spec.files.Sum(f=>Bytes(FileFor(spec,f))==Convert.ToInt64(f[1])?Convert.ToInt64(f[1]):Bytes(FileFor(spec,f)+".partial"));
   bool ok=IsReady(key);
   button.Content=activeModel==key?Lang.T("暂停"):ok?Lang.T("重新校验"):bytes>0?Lang.T("继续下载"):Lang.T("下载模型");
   button.IsEnabled=activeModel==null||activeModel==key;
   M<TextBlock>(key+"Status").Text=activeModel==key?Lang.T("处理中"):ok?Lang.T("已安装，可离线复核"):bytes>0?Lang.T("已保存 ")+(bytes/1e9).ToString("0.00")+" GB":Lang.T("未安装");
  }
  M<Button>("storeChange").IsEnabled=M<Button>("done").IsEnabled=M<Button>("location").IsEnabled=activeModel==null;
  M<TextBlock>("storage").Text=Lang.T("保存到  ")+store;
  M<TextBlock>("storage").ToolTip=store;
 }
 void Notice(string text){
  M<TextBlock>("info").Text=text;M<TextBlock>("info").ToolTip=text;
 }
 void DownloadStatus(string line){
  if(activeModel==null)return;
  try{
   var data=json.Deserialize<Dictionary<string,object>>(line);
   double value=Convert.ToDouble(data["done"]),total=Convert.ToDouble(data["total"]);
   M<ProgressBar>("meter").Value=100*value/total;
   Notice(String.Format("{0}    {1:P1}    {2:F2} / {3:F2} GB    {4}",catalog[activeModel].name,value/total,value/1e9,total/1e9,data["state"]));
  }catch(Exception){Notice(line);}
 }
 void PauseDownload(){
  if(stopFile==null)return;
  try{File.WriteAllText(stopFile,"pause");M<Button>(activeModel).IsEnabled=false;Notice(Lang.T("正在暂停，等待当前网络请求结束…"));}
  catch(Exception ex){Notice(ex.Message);}
 }
 async void Download(string key){
  if(activeModel!=null){if(activeModel==key)PauseDownload();return;}
  try{
   activeModel=key;
   stopFile=Path.Combine(home,".pause-"+Guid.NewGuid().ToString("N"));
   RefreshModels();Notice(Lang.T("准备校验文件和可用空间…"));
   M<ProgressBar>("meter").Value=0;
   var start=new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -X utf8 -u model_store.py "+key);
   start.EnvironmentVariables["VALCUT_LANG"]=Lang.Code;
   start.WorkingDirectory=root;start.UseShellExecute=false;start.CreateNoWindow=true;
   start.RedirectStandardOutput=start.RedirectStandardError=true;
   start.StandardOutputEncoding=start.StandardErrorEncoding=Encoding.UTF8;
   start.EnvironmentVariables["POV_STUDIO_CANCEL"]=stopFile;
   using(var p=new Process{StartInfo=start}){
    p.Start();var errors=p.StandardError.ReadToEndAsync();
    string line;
    while((line=await p.StandardOutput.ReadLineAsync())!=null)DownloadStatus(line);
    await Task.Run(()=>p.WaitForExit());
    string err=(await errors).Trim();
    if(p.ExitCode==0&&IsReady(key)){
     M<ComboBox>("backend").SelectedIndex=key=="gemma"?1:0;
     Notice(Lang.T("校验通过。已选中 ")+catalog[key].name+Lang.T("，返回后点击「复核已选」即可使用。"));
    }else if(File.Exists(stopFile))Notice(Lang.T("下载已暂停。点击「继续下载」可恢复。"));
    else Notice(err.Length>0?err:Lang.T("下载未完成，请检查磁盘和网络。"));
   }
  }catch(Exception ex){Notice(ex.Message);}
  finally{
   try{if(stopFile!=null&&File.Exists(stopFile))File.Delete(stopFile);}catch(IOException){}
   activeModel=null;stopFile=null;RefreshModels();
  }
 }
 void CreateModelsWindow(){
  using(var reader=File.OpenRead(Path.Combine(root,"Models.xaml")))dialog=(Window)XamlReader.Load(reader);
  Lang.Bind(dialog)();
  InitPreferences();InitUpdates();
  foreach(var name in new[]{"qwen","gemma"}){
   string key=name;M<Button>(key).Click+=(s,e)=>Download(key);
  }
  M<Button>("done").Click+=(s,e)=>dialog.Close();
  M<Button>("browse").Click+=(s,e)=>{try{Directory.CreateDirectory(store);Open(store);}catch(Exception ex){Notice(ex.Message);}};
  M<Button>("location").Click+=(s,e)=>{
   using(var d=new Forms.FolderBrowserDialog{Description=Lang.T("选择模型文件夹。已下载的文件保留在原位置。")}){
    if(d.ShowDialog()!=Forms.DialogResult.OK)return;
    try{
     File.WriteAllText(Path.Combine(home,"model-location.txt"),d.SelectedPath);
     store=d.SelectedPath;UpdateFolders();
     M<ProgressBar>("meter").Value=0;RefreshModels();Notice(Lang.T("目录已切换。原有文件未移动，切回原目录即可继续使用。"));
    }catch(Exception ex){Notice(ex.Message);}
   }
  };
  dialog.Closing+=(s,e)=>{if(updating!=null){e.Cancel=true;updating.Cancel();}else if(activeModel!=null){e.Cancel=true;PauseDownload();}};
  RefreshModels();
  Notice(Lang.T("支持暂停和断点续传。选择已有模型目录可直接复用。"));
 }
 void ShowModels(){
  if(busy)return;
  Pause();CreateModelsWindow();dialog.Owner=w;
  dialog.MaxHeight=SystemParameters.WorkArea.Height;
  dialog.MaxWidth=SystemParameters.WorkArea.Width;
  double scale=Math.Min(1,Math.Min((dialog.MaxHeight-42)/610,(dialog.MaxWidth-20)/728));
  ((FrameworkElement)dialog.Content).LayoutTransform=new ScaleTransform(scale,scale);
  dialog.ShowDialog();
 }
 void TestModels(string file){
  CreateModelsWindow();
  for(int i=0;i<4;i++){
   M<TabControl>("prefsTabs").SelectedIndex=i;
   SaveSettingsImage(i==0?file:file+"."+i+".png");
  }
 }
 void SaveSettingsImage(string file){
  var content=(FrameworkElement)dialog.Content;
  var size=new Size(728,610);
  content.Measure(size);content.Arrange(new Rect(size));content.UpdateLayout();
  var bmp=new RenderTargetBitmap(728,610,96,96,PixelFormats.Pbgra32);
  bmp.Render(content);
  var png=new PngBitmapEncoder();png.Frames.Add(BitmapFrame.Create(bmp));
  using(var f=File.Create(file))png.Save(f);
 }
}
