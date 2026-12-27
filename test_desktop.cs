// Compile as a separate executable beside the staged app. Never included in Setup.
using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using System.Threading.Tasks;

partial class Studio {
 static void Require(bool condition,string message){if(!condition)throw new Exception(message);}
 void Press(string name){B(name).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));}
 async Task Exercise(string[] input){
  Require(inLibrary&&!B("scan").IsEnabled,"A fresh bin must be empty");
  AddMedia(input);
  Require(File.Exists(BinPath),"Bin persistence failed: "+Text("status").Text);
  AddMedia(input);
  Require(bin.Count==input.Length&&!busy,"Import did not deduplicate, or started a task");
  Press("noneMedia");
  Require(!B("scan").IsEnabled,"Empty selection should disable detection");
  for(int i=0;i<input.Length-1;i++)bin[i].Pick=true;
  Require(SelectedMedia().SequenceEqual(input.Take(input.Length-1)),"Selection mismatch");
  TestLanguageSwitch();
  Require(!Directory.Exists(ProjectRoot)&&!File.Exists(LogFile),"Import created a job");
  Require(!File.ReadAllText(BinPath).Contains("Preview"),"UI labels persisted");
  CreateModelsWindow();
  M<ComboBox>("backend").SelectedIndex=1;
  M<ComboBox>("backend").SelectedIndex=2;
  prefs.projects=Path.Combine(home,"Projects 测试");
  prefs.exports=Path.Combine(home,"Exports");
  SavePreferences();ReadPreferences();
  Require(backend==1&&ProjectRoot.EndsWith("Projects 测试"),"Preferences did not survive or Flash persisted");
  prefs.logging=false;LogTask("scan","OK",1);Require(!File.Exists(LogFile),"Log switch failed");
  prefs.logging=true;SavePreferences();
  Press("scan");
  Require(busy&&!B("scan").IsEnabled,"Explicit detection did not start");
  while(busy)await Task.Delay(100);
  Require(!inLibrary&&File.Exists(Path.Combine(work,"candidates.json")),"Scan failed "+Text("status").Text);
  Require(!File.Exists(Path.Combine(work,"approved.json")),"Automatic approval");
  var sources=json.Deserialize<string[]>(File.ReadAllText(Path.Combine(work,"sources.json")));
  Require(sources.SequenceEqual(input.Take(input.Length-1)),"Unselected input was included");
  Require(File.Exists(LogFile)&&File.ReadAllText(LogFile).Contains("OK")&&!File.ReadAllText(LogFile).Contains(input[0]),"Log missing or disclosed path");
  Require(rows.All(r=>!r.Pick||r.eligible&&Multi(r)),"Ineligible clip preselected");
  var chosen=rows.Where(r=>r.Pick).Select(r=>r.id).ToArray();
  Require(B("export").IsEnabled==(chosen.Length>0),"Export state");
  Press("libraryTab");
  N<ComboBox>("mode").SelectedIndex=1;
  Press("reviewTab");
  Require(Index("mode")==0&&rows.Where(r=>r.Pick).Select(r=>r.id).SequenceEqual(chosen),"Review state lost");
  Press("libraryTab");Press("removeMedia");
  Require(bin.Count==1&&input.All(File.Exists),"Remove changed original files");
  Console.WriteLine("PASS  {0} in bin, {1} processed, {2} candidates, {3} preselected, no approval",input.Length,sources.Length,rows.Count,chosen.Length);
  Console.WriteLine(work);
 }
 [STAThread] public static int DesktopMain(string[] args){
  string profile=Environment.GetEnvironmentVariable("POV_STUDIO_HOME");
  if(args.Length<2||String.IsNullOrEmpty(profile)||Directory.Exists(profile)||
     !File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"installed.flag")))return 2;
  var app=new Application{ShutdownMode=ShutdownMode.OnExplicitShutdown};
  app.Dispatcher.BeginInvoke(new Action(async ()=>{
   try{await new Studio().Exercise(args);app.Shutdown(0);}
   catch(Exception e){Console.Error.WriteLine(e);app.Shutdown(1);}
  }));
  return app.Run();
 }
}
class DesktopTest {
 [STAThread] static int Main(string[] args){return Studio.DesktopMain(args);}
}
