using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Markup;
using System.Windows.Media;
using Microsoft.Win32;

partial class Studio {
 public class Recipe {
  public int version {get;set;}
  public double[] heads {get;set;}
  public double[] tails {get;set;}
  public int effect {get;set;}
  public int speed {get;set;}
  public int mix {get;set;}
  public int beat {get;set;}
  public int pins {get;set;}
  public int[] origins {get;set;}
  public double[] Slots(){
   return new[]{heads[0],tails[0],heads[1],tails[1],heads[2],tails[2],(double)effect,speed,beat,mix};
  }
  public static Recipe From(double[] a){
   return new Recipe{version=2,heads=new[]{a[0],a[2],a[4]},tails=new[]{a[1],a[3],a[5]},
    effect=(int)a[6],speed=(int)a[7],beat=(int)a[8],mix=(int)a[9]};
  }
 }
 class StyleRow {
  public string name {get;set;}
  public Recipe value {get;set;}
  public override string ToString(){return name;}
 }
 class StyleList {
  public StyleRow[] items {get;set;}
  public int skipped {get;set;}
 }
 class StyleOption {
  public string title;
  public double value;
  public int origin;
  public override string ToString(){return title;}
 }
 partial class MixWindow {
  Recipe activeRecipe;
  void SyncMixerOptions(){
   if(activeRecipe==null)return;
   int[] values={Box("fx").SelectedIndex,Box("speed").SelectedIndex,Box("mix").SelectedIndex};
   int[] current={activeRecipe.effect,activeRecipe.speed,activeRecipe.mix};
   int[] indices={6,7,9};
   for(int j=0;j<3;j++){
    if(current[j]<0||values[j]==current[j])continue;
    if(activeRecipe.origins!=null)activeRecipe.origins[indices[j]]=-1;
    current[j]=values[j];
   }
   activeRecipe.effect=current[0];activeRecipe.speed=current[1];activeRecipe.mix=current[2];
  }
  void EditMix(){
   if(running)return;
   Play(false);
   string file=null;
   if(activeStyle!=null){
    try{
     var cache=Directory.CreateDirectory(Path.Combine(studio.home,"reference"));
     file=Path.Combine(cache.FullName,"active-style.json");
     File.WriteAllText(file,studio.json.Serialize(activeStyle));
    }catch(Exception ex){Message(ex.Message);return;}
   }
   studio.OpenMixer(ui,activeRecipe,AdoptRecipe,file);
  }
  void AdoptRecipe(Recipe recipe){
   activeRecipe=recipe;activeStyle=null;
   if(recipe!=null){
    updating=true;
    try{
     if(recipe.effect>=0)Box("fx").SelectedIndex=recipe.effect;
     if(recipe.speed>=0)Box("speed").SelectedIndex=recipe.speed;
     if(recipe.mix>=0)Box("mix").SelectedIndex=recipe.mix;
    }finally{updating=false;}
   }
   Change(list.SelectedIndex);
  }
 }

 void OpenMixer(Window owner,Recipe current,Action<Recipe> adopt,string initialFile){
  try{Mixer(owner,current,adopt,initialFile);}catch(Exception ex){Error(ex);}
 }
 void Mixer(Window owner,Recipe current,Action<Recipe> adopt,string initialFile){
  Window dialog;
  using(var input=File.OpenRead(Path.Combine(root,"Mixer.xaml")))dialog=(Window)XamlReader.Load(input);
  dialog.Owner=owner;dialog.MaxHeight=SystemParameters.WorkArea.Height;Lang.Bind(dialog)();
  dialog.Title="VALCUT 1.72   ·   "+Lang.T("自由组合");
  var folder=Path.Combine(home,"styles");Directory.CreateDirectory(folder);
  var cache=Path.Combine(home,"reference");Directory.CreateDirectory(cache);
  var extras=new List<string>();
  if(initialFile!=null)extras.Add(initialFile);
  Func<string,Button> button=id=>(Button)dialog.FindName(id);
  var status=(TextBlock)dialog.FindName("status");
  var timing=(UniformGrid)dialog.FindName("timing");
  var finish=(UniformGrid)dialog.FindName("finish");
  var source=(ComboBox)dialog.FindName("baseStyle");
  var boxes=new ComboBox[10];
  var locks=new CheckBox[10];
  var random=new Random();
  var roles=new[]{"前段","中段","后段","转场","变速","卡点微调","配乐混音"};
  var explicitValues=new[]{
   new[]{"沿用当前","自动搭配","短模糊","淡黑","直接切镜","跟随镜头运动"},
   new[]{"沿用当前","原速","末杀慢放 · 0.7×","智能变速 · 慢放与转点"},
   new[]{"沿用当前","关闭卡点","最多 0.20 秒","最多 0.35 秒","最多 0.52 秒"},
   new[]{"沿用当前","从头播放 · 固定音量","高潮对位","原声优先 · 配乐避让","高潮对位 + 配乐避让"}
  };
  Func<int,double,string> describe=(i,v)=>i<6?(v==0?Lang.T("保留原切点"):v.ToString("0.###")+" s"):Lang.T(explicitValues[i-6][(int)v+1]);
  for(int k=0;k<7;k++){
   var card=new StackPanel();
   var title=new TextBlock{Text=Lang.T(roles[k]),FontWeight=FontWeights.Bold,FontSize=14,VerticalAlignment=VerticalAlignment.Center};
   int start=k<3?2*k:k+3;
   if(k<3)card.Children.Add(title);
   for(int i=start;i<start+(k<3?2:1);i++){
    var row=new DockPanel{Margin=new Thickness(0,k<3?7:0,0,5)};
    var pin=locks[i]=new CheckBox{Content=Lang.T("锁定"),Foreground=Brushes.LightSteelBlue,VerticalAlignment=VerticalAlignment.Center,FontSize=12};
    DockPanel.SetDock(pin,Dock.Right);row.Children.Add(pin);
    row.Children.Add(k<3?new TextBlock{Text=Lang.T(i%2==0?"击杀前":"击杀后"),Foreground=Brushes.LightSteelBlue,FontSize=12}:title);
    card.Children.Add(row);
    var box=boxes[i]=new ComboBox{Height=30,VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,3,5,3),FontSize=13,MaxDropDownHeight=330};
    pin.Checked+=(s,e)=>box.IsEnabled=false;
    pin.Unchecked+=(s,e)=>box.IsEnabled=true;
    box.SelectionChanged+=(s,e)=>box.ToolTip=box.SelectedItem==null?null:box.SelectedItem.ToString();
    card.Children.Add(box);
   }
   (k<3?timing:finish).Children.Add(new Border{CornerRadius=new CornerRadius(8),Margin=new Thickness(0,0,7,7),Padding=new Thickness(12,10,12,11),
    Background=new SolidColorBrush(Color.FromRgb(27,42,54)),Child=card});
  }
  Func<Recipe> collect=()=>{
   var options=boxes.Select(b=>(StyleOption)b.SelectedItem).ToArray();
   var r=Recipe.From(options.Select(o=>o.value).ToArray());
   r.origins=options.Select(o=>o.origin).ToArray();
   for(int i=0;i<10;i++)if(locks[i].IsChecked==true)r.pins|=1<<i;
   return r;
  };
  Action<int> fill=index=>{
   for(int i=0;i<10;i++)if(locks[i].IsChecked!=true)boxes[i].SelectedIndex=index;
  };
  Action<Recipe> restore=recipe=>{
   var slots=recipe.Slots();
   for(int i=0;i<10;i++){
    var box=boxes[i];double v=slots[i];
    var all=box.Items.Cast<StyleOption>().ToList();
    int origin=recipe.origins==null?0:recipe.origins[i];
    int idx=all.FindIndex(x=>x.value==v&&x.origin==origin);
    if(idx<0)idx=all.FindIndex(x=>x.value==v);
    locks[i].IsChecked=(recipe.pins&(1<<i))!=0;
    if(idx<0)idx=box.Items.Add(new StyleOption{title=Lang.T("已保存")+"  ·  "+describe(i,v),value=v});
    box.SelectedIndex=idx;
   }
  };
  bool working=false,loaded=false;
  Recipe chosen=null;
  Action enable=()=>{
   foreach(var key in new[]{"panel","shuffle","apply","save"})((FrameworkElement)dialog.FindName(key)).IsEnabled=loaded&&!working;
   button("add").IsEnabled=button("detach").IsEnabled=!working;
  };
  Func<bool,System.Threading.Tasks.Task> populate=async append=>{
   var previous=loaded?collect():null;
   working=true;enable();SetBusy(true);
   status.Text=Lang.T("正在读取风格元素…");
   try{
    await Run(cache,"reference --library"+String.Concat(extras.Select(f=>" --add "+Q(f))));
    var data=json.Deserialize<StyleList>(File.ReadAllText(Path.Combine(cache,"style-library.json")));
    string[] captions={"A  渐进快切","B  舒展叙事","C  末段加速","D  中段留白","E  强瞬态","F  稳步推进","G  多杀手剪","H  逐杀手剪"};
    for(int i=0;i<Math.Min(8,data.items.Length);i++)data.items[i].name=Lang.T(captions[i]);
    int fromFile=data.items.Length-1;
    if(initialFile==Path.Combine(cache,"active-style.json")&&extras.Count==1){
     var selectedValue=data.items.Last().value.Slots();
     int existing=Array.FindIndex(data.items,0,fromFile,r=>r.value.Slots().SequenceEqual(selectedValue));
     if(existing>=0){data.items=data.items.Take(fromFile).ToArray();fromFile=existing;}
     else data.items[fromFile].name=Lang.T("已采用的参考风格");
    }
    source.ItemsSource=data.items;
    source.SelectedIndex=extras.Count>0?fromFile:0;
    for(int i=0;i<10;i++){
     int slot=i;
     var box=boxes[i];
     box.Items.Clear();
     foreach(var item in data.items){
      double v=item.value.Slots()[slot];
      box.Items.Add(new StyleOption{origin=box.Items.Count<8?box.Items.Count+1:0,title=item.name+"  ·  "+describe(slot,v),value=v});
     }
     if(i<6)box.Items.Add(new StyleOption{origin=-1,title=describe(i,0),value=0});
     else for(int j=-1;j<explicitValues[i-6].Length-1;j++)
      box.Items.Add(new StyleOption{origin=-1,title=describe(i,j),value=j});
    }
    if(previous!=null)restore(previous);
    else if(current!=null&&extras.Count==0)restore(current);
    else if(initialFile!=null){
     var imported=data.items[fromFile].value;
     var builtin=Array.FindIndex(data.items,0,8,v=>v.value.Slots().SequenceEqual(imported.Slots()));
     if(builtin>=0&&imported.origins==null)imported.origins=Enumerable.Repeat(builtin+1,10).ToArray();
     restore(imported);
    }
    else fill(source.SelectedIndex);
    loaded=true;
    status.Text=String.Format(Lang.T("可用风格 {0}  ·  跳过无效文件 {1}"),data.items.Length,data.skipped);
    if(append)status.Text=Lang.T("已加入下拉列表。点「填入未锁定项」可整体采用。");
   }catch(Exception ex){
    if(append)extras.RemoveAt(extras.Count-1);
    status.Text=ex.Message;
   }finally{working=false;SetBusy(false);enable();}
  };
  button("all").Click+=(s,e)=>fill(source.SelectedIndex);
  button("shuffle").Click+=(s,e)=>{
   for(int i=0;i<10;i++)if(locks[i].IsChecked!=true){
    var box=boxes[i];var prior=(StyleOption)box.SelectedItem;
    var pool=box.Items.Cast<StyleOption>().Where(o=>o.value!=prior.value).GroupBy(o=>o.value).Select(g=>g.First()).ToList();
    if(pool.Count>0)box.SelectedItem=pool[random.Next(pool.Count)];
   }
  };
  button("add").Click+=async(s,e)=>{
   var file=new OpenFileDialog{InitialDirectory=folder,Filter="VALCUT|*.json"};
   if(file.ShowDialog(dialog)!=true)return;
   extras.Add(file.FileName);await populate(true);
  };
  button("save").Click+=(s,e)=>{
   var file=new SaveFileDialog{InitialDirectory=folder,Filter="VALCUT|*.json",FileName="VALCUT-Mix-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".json"};
   try{
    if(file.ShowDialog(dialog)!=true)return;
    if(!file.FileName.EndsWith(".json",StringComparison.OrdinalIgnoreCase)||File.Exists(file.FileName))
     throw new Exception(Lang.T("请为模板选择新的 JSON 文件名"));
    using(var f=new FileStream(file.FileName,FileMode.CreateNew,FileAccess.Write))
    using(var output=new StreamWriter(f))output.Write(json.Serialize(collect()));
    status.Text=Lang.T("已保存模板   ")+Path.GetFileName(file.FileName);
   }catch(Exception ex){status.Text=ex.Message;}
  };
  button("apply").Visibility=adopt==null?Visibility.Collapsed:Visibility.Visible;
  button("apply").Click+=(s,e)=>{chosen=collect();dialog.DialogResult=true;};
  button("detach").Visibility=current==null||adopt==null?Visibility.Collapsed:Visibility.Visible;
  button("detach").Click+=(s,e)=>dialog.DialogResult=true;
  dialog.Closing+=(s,e)=>{if(working)e.Cancel=true;};
  dialog.Loaded+=async(s,e)=>await populate(false);
  enable();
  if(dialog.ShowDialog()==true&&adopt!=null)adopt(chosen);
 }
}
