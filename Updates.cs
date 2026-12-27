using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using Forms=System.Windows.Forms;

// The API provides metadata only. URLs, installer names and version format are fixed here.
public sealed class StableRelease {
 public const string Releases="https://github.com/Eason-LYU/valcut/releases";
 const string Latest="https://api.github.com/repos/Eason-LYU/valcut/releases/latest";
 public string VersionText,Notes,Hash;
 public long Bytes;
 public bool Newer;
 public string FileName{get{return "VALCUT-"+VersionText+"-Windows-x64-Setup.exe";}}
 public string Url{get{return Releases+"/download/v"+VersionText+"/"+FileName;}}
 public class Metadata {
  public string tag_name {get;set;}
  public bool draft {get;set;}
  public bool prerelease {get;set;}
  public string body {get;set;}
  public Asset[] assets {get;set;}
 }
 public class Asset {
  public string name {get;set;}
  public string state {get;set;}
  public string digest {get;set;}
  public long size {get;set;}
 }
 public static StableRelease Parse(string raw,Version current){
  var item=new JavaScriptSerializer().Deserialize<Metadata>(raw);
  if(item==null||item.draft||item.prerelease||!Regex.IsMatch(item.tag_name??"",@"\Av[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\z"))
   throw new InvalidDataException("Invalid stable release");
  var version=item.tag_name.Substring(1);
  var rel=new StableRelease{VersionText=version,Notes=item.body??"",Newer=new Version(version)>current};
  if(!rel.Newer)return rel;
  foreach(var a in item.assets??new Asset[0]){
   if(a.name!=rel.FileName||a.state!="uploaded")continue;
   if(rel.Hash!=null||a.size<1||a.size>2147483648L||!Regex.IsMatch(a.digest??"",@"\Asha256:[0-9a-fA-F]{64}\z"))
    throw new InvalidDataException("Invalid setup metadata");
   rel.Hash=a.digest.Substring(7);rel.Bytes=a.size;
  }
  if(rel.Hash==null)throw new InvalidDataException("Missing setup or SHA-256");
  return rel;
 }
 static HttpWebResponse Request(string url,CancellationToken token){
  var uri=new Uri(url);
  for(int hop=0;hop<5;hop++){
   token.ThrowIfCancellationRequested();
   if(uri.Scheme!="https"||!uri.IsDefaultPort||uri.UserInfo!=""||
      !(uri.Host=="api.github.com"||uri.Host=="github.com"||uri.Host=="release-assets.githubusercontent.com"||uri.Host=="objects.githubusercontent.com"))
     throw new InvalidDataException("Unexpected update host");
   var req=(HttpWebRequest)WebRequest.Create(uri);
   req.AllowAutoRedirect=false;req.UserAgent="VALCUT-Windows";req.Timeout=20000;req.ReadWriteTimeout=20000;
   using(token.Register(req.Abort)){
    var response=(HttpWebResponse)req.GetResponse();
    if(response.StatusCode==HttpStatusCode.OK)return response;
    using(response){
     int status=(int)response.StatusCode;
     if(status<300||status>=400||response.Headers["Location"]==null)throw new InvalidDataException("Unexpected HTTP status");
     uri=new Uri(uri,response.Headers["Location"]);
    }
   }
  }
  throw new InvalidDataException("Too many redirects");
 }
 public static StableRelease Check(Version current,CancellationToken token){
  ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
  using(var response=Request(Latest,token))
  using(var body=response.GetResponseStream())
  using(var raw=new MemoryStream()){
   var buf=new byte[16384];int n;
   while((n=body.Read(buf,0,buf.Length))>0){
    token.ThrowIfCancellationRequested();
    if(raw.Length+n>1024*1024)throw new InvalidDataException("Oversized metadata");
    raw.Write(buf,0,n);
   }
   return Parse(Encoding.UTF8.GetString(raw.ToArray()),current);
  }
 }
 public void Validate(Stream file){
  if(!Newer||file.Length!=Bytes)throw new InvalidDataException("Incomplete setup");
  using(var sha=SHA256.Create()){
   var actual=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
   if(!String.Equals(actual,Hash,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("SHA-256 mismatch");
  }
 }
 [ComImport,Guid("CD45F185-1B21-48E2-967B-EAD743A8914E"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
 interface IZoneIdentifier {
  void GetId(out uint zone);
  void SetId(uint zone);
  void Remove();
 }
 static void MarkInternetDownload(string path){
  var clsid=new Guid("0968E258-16C7-4DBA-AA86-462DD61E31A3");
  object marker=Activator.CreateInstance(Type.GetTypeFromCLSID(clsid,true));
  try{
   ((IZoneIdentifier)marker).SetId(3);
   ((IPersistFile)marker).Save(path,true);
  }finally{Marshal.FinalReleaseComObject(marker);}
 }
 public string Download(string folder,CancellationToken token,IProgress<int> progress){
  if(!Newer)throw new InvalidOperationException();
  string target=Path.Combine(folder,FileName);
  if(File.Exists(target)){
   using(var existing=File.OpenRead(target))Validate(existing);
   return target;
  }
  string tmp=target+"."+Guid.NewGuid().ToString("N")+".partial";
  try{
   using(var response=Request(Url,token))
   using(var body=response.GetResponseStream())
   using(var file=new FileStream(tmp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
    var buf=new byte[262144];int n,last=-1;
    while((n=body.Read(buf,0,buf.Length))>0){
     token.ThrowIfCancellationRequested();
     if(file.Position+n>Bytes)throw new InvalidDataException("Oversized setup");
     file.Write(buf,0,n);
     int percent=(int)(file.Position*100/Bytes);
     if(percent!=last){progress.Report(percent);last=percent;}
    }
    file.Position=0;Validate(file);
   }
   token.ThrowIfCancellationRequested();
   MarkInternetDownload(tmp);
   File.Move(tmp,target);
   return target;
  }finally{if(File.Exists(tmp))File.Delete(tmp);}
 }
}

partial class Studio {
 CancellationTokenSource updating;
 StableRelease available;
 string downloaded;
 void InitUpdates(){
  available=null;downloaded=null;
  M<Button>("checkUpdate").Click+=(s,e)=>UpdateTask(false);
  M<Button>("fetchUpdate").Click+=(s,e)=>UpdateTask(true);
  M<Button>("stopUpdate").Click+=(s,e)=>{if(updating!=null)updating.Cancel();};
  M<Button>("releases").Click+=(s,e)=>Open(StableRelease.Releases);
  M<Button>("installUpdate").Click+=(s,e)=>{
   if(updating!=null||downloaded==null||activeModel!=null||busy)return;
   if(MessageBox.Show(dialog,Lang.T("即将退出瓦片并打开安装向导。安装包未签名，请核对来源后继续。"),
      "VALCUT",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
   try{
    SaveDraft();
    if(draftFailed)throw new IOException(Lang.T("无法保存审核草稿  "));
    using(var file=File.OpenRead(downloaded)){
     available.Validate(file);
     Process.Start(new ProcessStartInfo(downloaded){UseShellExecute=true,WorkingDirectory=Path.GetDirectoryName(downloaded)});
    }
    dialog.Close();w.Close();
   }catch(Exception ex){M<TextBlock>("updateState").Text=ex.Message;}
  };
 }
 async void UpdateTask(bool fetch){
  if(updating!=null||activeModel!=null||busy)return;
  string folder=null;
  if(fetch){
   if(available==null||!available.Newer)return;
   using(var picker=new Forms.FolderBrowserDialog{Description=Lang.T("选择安装包保存目录"),SelectedPath=ExportRoot}){
    if(picker.ShowDialog()!=Forms.DialogResult.OK)return;
    folder=picker.SelectedPath;
   }
  }
  var state=M<TextBlock>("updateState");
  var notes=M<TextBox>("releaseNotes");
  var meter=M<ProgressBar>("updateProgress");
  updating=new CancellationTokenSource();
  var token=updating.Token;
  var sw=Stopwatch.StartNew();
  string result="failed";
  try{
   downloaded=null;
   M<Button>("installUpdate").Visibility=M<Button>("fetchUpdate").Visibility=Visibility.Collapsed;
   M<Button>("stopUpdate").Visibility=Visibility.Visible;
   M<Button>("checkUpdate").IsEnabled=M<Button>("done").IsEnabled=false;
   M<Button>("qwen").IsEnabled=M<Button>("gemma").IsEnabled=false;
   meter.Value=0;meter.IsIndeterminate=!fetch;
   if(fetch){
    state.Text=Lang.T("正在下载并校验安装包…");
    var progress=new Progress<int>(p=>{if(updating!=null)meter.Value=p;});
    downloaded=await Task.Run(()=>available.Download(folder,token,progress));
    state.Text=Lang.T("SHA-256 校验通过。安装包未签名。");
    notes.Text=downloaded+Environment.NewLine+"SHA-256  "+available.Hash;
    meter.Value=100;
    M<Button>("installUpdate").Visibility=Visibility.Visible;
   }else{
    available=null;
    notes.Text="";
    state.Text=Lang.T("正在检查 GitHub 正式版…");
    available=await Task.Run(()=>StableRelease.Check(typeof(Studio).Assembly.GetName().Version,token));
    token.ThrowIfCancellationRequested();
    state.Text=(available.Newer?Lang.T("发现新版本  "):Lang.T("已是最新或更高版本。GitHub 正式版  "))+"v"+available.VersionText+
     (available.Newer?"  ·  "+(available.Bytes/1048576.0).ToString("0.0")+" MB":"");
    notes.Text=available.Notes;
   }
   result="OK";
  }catch(Exception ex){
   result=token.IsCancellationRequested?"cancelled":"failed";
   state.Text=token.IsCancellationRequested?Lang.T("已取消更新操作"):Lang.T("更新失败，请检查网络或查看发布页。");
   notes.Text=ex.Message;
  }finally{
   LogTask(fetch?"download":"update",result,sw.Elapsed.TotalSeconds);
   meter.IsIndeterminate=false;
   updating.Dispose();updating=null;
   M<Button>("checkUpdate").IsEnabled=true;
   M<Button>("stopUpdate").Visibility=Visibility.Collapsed;
   if(available!=null&&available.Newer&&downloaded==null)M<Button>("fetchUpdate").Visibility=Visibility.Visible;
   RefreshModels();
  }
 }
}
