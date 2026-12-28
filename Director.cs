using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Input;

partial class Studio {
 partial class MixWindow {
  public class Context { public string focus {get;set;} public int? kill {get;set;} }
  class VersionEntry { public string name;public Proposal proposal;public int parent; }
  readonly List<VersionEntry> versions=new List<VersionEntry>();
  int activeVersion;
  void Director(){
   if(running||plan==null)return;
   Play(false);
   try{Conversation();}catch(Exception ex){Message(ex.Message);}
  }
  void Conversation(){
   Window d;
   using(var input=File.OpenRead(Path.Combine(studio.root,"Director.xaml")))d=(Window)XamlReader.Load(input);
   d.Owner=ui;Lang.Bind(d)();d.MaxHeight=SystemParameters.WorkArea.Height;
   d.Title="VALCUT 1.8   ·   "+Lang.T("AI 导演");
   Func<string,Button> button=id=>(Button)d.FindName(id);
   Func<string,TextBlock> label=id=>(TextBlock)d.FindName(id);
   var history=(ListBox)d.FindName("versions");
   var brief=(TextBox)d.FindName("brief");
   var model=(ComboBox)d.FindName("backend");
   var player=(MediaElement)d.FindName("video");
   var viewer=(Border)d.FindName("viewer");
   var examples=(WrapPanel)d.FindName("examples");
   var go=button("go");var previewButton=button("preview");var apply=button("apply");
   var status=label("status");
   model.ItemsSource=new[]{Lang.T("快速规则 · 不加载模型"),"Qwen3-VL 8B  /  "+Lang.T("本地"),"Gemma 4 12B  /  "+Lang.T("本地")};
   model.SelectedIndex=0;
   label("candidates").Text=String.Join("\n",pool.Select((c,i)=>(i+1)+"   "+c.id+"   "+c.kills+"K   "+c.player));
   var current=Options();
   if(versions.Count==0||studio.json.Serialize(versions[activeVersion].proposal.options)!=studio.json.Serialize(current)){
    versions.Clear();activeVersion=0;
    versions.Add(new VersionEntry{name=Lang.T("当前时间轴"),parent=-1,proposal=new Proposal{
     options=current,seconds=Math.Round(plan.duration,2),kills=order.Sum(c=>Count(c)),intent=new Intent(),
     context=new Context{focus=Current.id},labels=order.Select(c=>c.id+" · "+Badge(c)).ToArray()
    }});
   }
   Action stop=()=>{player.Close();player.Source=null;viewer.Visibility=Visibility.Collapsed;previewButton.Content=Lang.T("预览此版本");};
   Action<int> append=i=>{
    var v=versions[i];var p=v.proposal;
    history.Items.Add(new ListBoxItem{Content=new TextBlock{
     Text="V"+i+(v.parent>=0?"   ←   V"+v.parent:"")+"     "+p.seconds.ToString("0.00")+" s    /    "+p.kills+"K\n"+v.name,
     TextWrapping=TextWrapping.Wrap,MaxHeight=88,LineHeight=22,Padding=new Thickness(9),Foreground=Brushes.White,
     Background=Ink(i==activeVersion?"#225147":"#253745")},Margin=new Thickness(0,0,0,4),ToolTip=v.name});
   };
   for(int i=0;i<versions.Count;i++)append(i);
   bool busy=false;
   Action refresh=()=>{
    int index=history.SelectedIndex;if(index<0)return;
    var entry=versions[index];var p=entry.proposal;
    var parent=versions[Math.Max(0,entry.parent)].proposal;
    label("title").Text="V"+index+"     "+p.seconds.ToString("0.00")+" s     /     "+p.kills+" K";
    label("delta").Text=entry.parent<0?Lang.T("原始方案，可从这里重新开始"):
     String.Format(Lang.T("对比 V{0}    {1} 秒    /    {2} 杀"),entry.parent,
      (p.seconds-parent.seconds).ToString("+0.00;-0.00;0.00"),(p.kills-parent.kills).ToString("+0;-0;0"));
    var lines=p.changes==null?"":String.Join("\n",p.changes)+"\n\n";
    var focus=p.context==null?null:p.context.focus;
    var orderText=String.Join("\n",p.labels.Select((s,i)=>(p.options.ids[i]==focus?"›  ":"    ")+(i+1)+"    "+s));
    label("detail").Text=lines+(entry.parent<0?"":Describe(p).Split('\n').First()+"\n")+
     (p.skipped>0?String.Format(Lang.T("已跳过 {0} 组难以分开的击杀"),p.skipped)+"\n":"")+
     Lang.T("片段顺序  ·  › 为当前指代")+"\n"+orderText;
    status.Text=Lang.T("下一条修改基于版本 ")+index+"    ·    Ctrl + Enter";
    status.ToolTip=status.Text;
    apply.IsEnabled=!busy&&index!=activeVersion;
   };
   history.SelectionChanged+=(s,e)=>{stop();refresh();};
   history.SelectedIndex=activeVersion;
   foreach(var prompt in new[]{"第2段第1杀慢放","再慢一点","中段快一点","第1段和第2段互换","配乐小一点","三杀以上，ACE 压轴"}){
    var b=new Button{Content=Lang.T(prompt),Margin=new Thickness(0,0,6,4),FontSize=12};
    b.Click+=(s,e)=>{brief.Text=(string)b.Content;brief.Focus();brief.CaretIndex=brief.Text.Length;};
    examples.Children.Add(b);
   }
   player.MediaEnded+=(s,e)=>stop();
   player.MediaFailed+=(s,e)=>{stop();status.Text=e.ErrorException.Message;};
   Action<bool> working=value=>{
    busy=running=value;studio.SetBusy(value);
    history.IsEnabled=brief.IsEnabled=model.IsEnabled=examples.IsEnabled=previewButton.IsEnabled=!value;
    go.Content=Lang.T(value?"停止任务":"生成方案");
    apply.IsEnabled=!value&&history.SelectedIndex!=activeVersion;
   };
   RoutedEventHandler submit=async(sender,e)=>{
    if(busy){studio.B("cancel").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));return;}
    bool preview=sender==previewButton;
    if(preview&&viewer.Visibility==Visibility.Visible){stop();return;}
    string prompt=brief.Text.Trim();
    if(!preview&&prompt.Length==0){brief.Focus();return;}
    string backend=new[]{"rules","qwen","gemma"}[model.SelectedIndex];
    if(!preview&&backend!="rules"&&!studio.IsReady(backend)){status.Text=Lang.T("请先在设置中下载所选模型，或改用快速规则");return;}
    var index=history.SelectedIndex;
    var parent=versions[index].proposal;
    stop();working(true);
    status.Text=Lang.T(preview?"正在本机编排并生成预览…":"正在本地核对选片条件…");
    try{
     File.WriteAllText(FileIn("director.request.json"),studio.json.Serialize(new{prompt=prompt,options=parent.options,context=parent.context}));
     await studio.Run(studio.work,preview?"director --preview":"director --backend "+backend);
     if(preview){
      viewer.Visibility=Visibility.Visible;
      player.Source=new Uri(FileIn("director.preview.mp4"));player.Play();
      previewButton.Content=Lang.T("停止预览");status.Text=Lang.T("预览版本 ")+index;
     }else{
      var p=studio.json.Deserialize<Proposal>(File.ReadAllText(FileIn("director.proposal.json")));
      if(p.options==null||p.options.pool==null||!p.options.pool.SequenceEqual(current.pool)||p.options.ids.Except(current.pool).Any())
       throw new Exception(Lang.T("导演指令格式无效"));
      versions.Add(new VersionEntry{proposal=p,name=prompt,parent=index});
      append(versions.Count-1);history.SelectedIndex=versions.Count-1;
      history.ScrollIntoView(history.SelectedItem);brief.Clear();
     }
    }catch(OperationCanceledException){status.Text=Lang.T("已停止分析");}
     catch(Exception ex){status.Text=ex.Message;}
     finally{working(false);status.ToolTip=status.Text;brief.Focus();}
   };
   go.Click+=submit;previewButton.Click+=submit;
   brief.PreviewKeyDown+=(s,e)=>{if(e.Key==Key.Enter&&Keyboard.Modifiers==ModifierKeys.Control){e.Handled=true;go.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));}};
   apply.Click+=(s,e)=>d.DialogResult=true;
   d.Closing+=(s,e)=>{if(busy)e.Cancel=true;else stop();};
   d.Loaded+=(s,e)=>brief.Focus();
   if(d.ShowDialog()==true){
    activeVersion=history.SelectedIndex;
    var selected=versions[activeVersion].proposal;
    Apply(studio.json.Serialize(selected.options));
    Change(Math.Max(0,Array.IndexOf(selected.options.ids,selected.context.focus)));
   }
  }
 }
}
