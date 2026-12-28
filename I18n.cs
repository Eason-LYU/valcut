using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

static class Lang {
 static Dictionary<string,string> labels;
 static string settings;
 public static string Code {get;private set;}
 public static void Init(string root,string home){
  labels=new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(Path.Combine(root,"i18n.json")));
  settings=Path.Combine(home,"language.txt");
  var code=Environment.GetEnvironmentVariable("VALCUT_LANG");
  if(String.IsNullOrEmpty(code)&&File.Exists(settings))code=File.ReadAllText(settings).Trim();
  if(code!="zh"&&code!="en")code=CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
  Code=code=="zh"?"zh":"en";
 }
 public static void Switch(bool save){
  Code=Code=="zh"?"en":"zh";
  if(save)File.WriteAllText(settings,Code);
 }
 public static string T(string original){
  string value;
  return Code=="en"&&labels.TryGetValue(original,out value)?value:original;
 }
 public static string Flag(string text){
  foreach(string prefix in new[]{"疑似重复 ","疑似不完整，优先核对 "})
   if(text.StartsWith(prefix,StringComparison.Ordinal))return T(prefix)+text.Substring(prefix.Length);
  return T(text);
 }
 public static string Reason(string text){
  if(Code!="en")return text;
  text=Regex.Replace(text,@"^(\d+/\d+) 行实录击杀者名字读数相符","$1 live killer names match");
  text=Regex.Replace(text,@"^(\d+/\d+) 行视角与击杀者读数相符","$1 POV and killer names match");
  return Regex.Replace(text,@"，第 (\d+) 行初读 (.*?)，放大后读为 ",", row $1 read as $2, enlarged reading: ");
 }
 // Capture only static labels at construction, before file paths and player data are loaded.
 static void Capture(DependencyObject node,List<Action> actions){
  var element=node as FrameworkElement;
  if(element!=null&&element.ToolTip is string){
   string tip=(string)element.ToolTip;
   if(labels.ContainsKey(tip))actions.Add(()=>element.ToolTip=T(tip));
  }
  var text=node as TextBlock;
  if(text!=null){
   string original=text.Text;
   if(labels.ContainsKey(original))actions.Add(()=>text.Text=T(original));
   return;
  }
  var tab=node as TabItem;
  if(tab!=null&&tab.Header is string){
   string caption=(string)tab.Header;
   actions.Add(()=>tab.Header=T(caption));
  }
  var control=node as ContentControl;
  if(control!=null&&control.Content is string){
   string original=(string)control.Content;
   if(labels.ContainsKey(original))actions.Add(()=>control.Content=T(original));
   return;
  }
  foreach(var child in LogicalTreeHelper.GetChildren(node).OfType<DependencyObject>())Capture(child,actions);
 }
 // Load the installed views without opening windows or reading a user project.
 public static void CheckVersions(string root){
  string number=typeof(Studio).Assembly.GetName().Version.ToString(3);
  if(number!=AppVersion.Number)throw new InvalidDataException("Assembly version mismatch");
  Init(root,root);
  foreach(var name in new[]{"Studio","Models","Reference","Montage","Director","Mixer"}){
   Window window;
   using(var input=File.OpenRead(Path.Combine(root,name+".xaml")))
    window=(Window)System.Windows.Markup.XamlReader.Load(input);
   var translate=Bind(window);
   foreach(var code in new[]{"zh","en"}){
    Code=code;
    translate();
    var badge=window.FindName("appVersion") as TextBlock;
    if(!window.Title.StartsWith("VALCUT "+number+" ") ||
       (name!="Reference" && name!="Montage" && (badge==null || !badge.Text.StartsWith("VALCUT "+number))))
     throw new InvalidDataException("Version mismatch in "+name+" ("+code+")");
   }
   window.Close();
  }
 }
 public static Action Bind(Window window){
  string title=window.Title;
  var actions=new List<Action>();
  Capture(window,actions);
  return ()=>{
   string caption=T(title);
   window.Title=AppVersion.Brand+"   ·   "+Regex.Replace(caption,@"^VALCUT\s*·\s*","");
   var badge=window.FindName("appVersion") as TextBlock;
   if(badge!=null)badge.Text=AppVersion.Brand+(window.FindName("prefsTabs")!=null?"    /    Windows x64":"");
   window.FontFamily=new System.Windows.Media.FontFamily(Code=="zh"?"Microsoft YaHei UI":"Segoe UI, Microsoft YaHei UI");
   foreach(var apply in actions)apply();
  };
 }
}

partial class Studio {
 Action translate;
 void SetupLanguage(){
  translate=Lang.Bind(w);
  translate();
  B("language").Content=Lang.Code=="zh"?"EN":"中文";
  B("language").Click+=(s,e)=>ChangeLanguage();
 }
 void ChangeLanguage(){
  if(busy)return;
  string error=null;
  try{Lang.Switch(!testMode);}catch(Exception ex){error=ex.Message;}
  translate();
  B("language").Content=Lang.Code=="zh"?"EN":"中文";
  BindMedia();
  Refresh();
  Status(error!=null?Lang.T("语言设置保存失败  ")+error:
    rows.Count>0?Lang.T("已打开  ")+work:Lang.T("本地模式已就绪"));
 }
 void TestLanguageSwitch(){
  var picks=rows.Select(r=>r.Pick).ToArray();
  var original=Current;
  var code=Lang.Code;
  for(int i=0;i<2;i++){
   ChangeLanguage();
   if((string)B("file").Content!=Lang.T("导入录像") ||
      (string)((ComboBoxItem)N<ComboBox>("inputMode").Items[0]).Content!=Lang.T("自动识别") ||
      (string)((ComboBoxItem)N<ComboBox>("style").Items[0]).Content!=Lang.T("原声复盘 16:9") ||
      !picks.SequenceEqual(rows.Select(r=>r.Pick))||Current!=original)
    throw new Exception("Language switch changed the project or missed a control");
  }
  if(Lang.Code!=code)throw new Exception("Language preference changed");
 }
}
