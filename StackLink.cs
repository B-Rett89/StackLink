using System;
using System.Linq;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Diagnostics;
using System.Net.NetworkInformation;
using System.Threading;

class StackLink : Form {

 bool serviceMode,locked,clipboardReady,changing;
 Button signin,arrange,pairPC;
 Process openEditor;
 Label serviceInfo;
 void RefreshSignIn(){
   serviceMode=SignIn.Enabled();
   signin.Text=serviceMode?"Disable lock screen access":"Enable lock screen access";
   masterButton.Enabled=slaveButton.Enabled=!serviceMode;
   arrange.Enabled=pairPC.Enabled=!serviceMode && openEditor==null;
   serviceInfo.Text=serviceMode?"Disable access before changing roles or pairing.":"Only the keyboard and mouse work before sign-in.";
   toggle.Text=running?(serviceMode?"Stop desktop sharing":"Stop"):"Start";
 }
 void ChangeSignIn(){
   if(changing)return;
   bool enable=!serviceMode;
   if(MessageBox.Show(this,enable?
     "Use the official Deskflow Windows service for this PC? Paired computers can use input at sign-in and administrator prompts. Sign-in still requires Windows credentials.\n\nThe service runs until disabled, even if this window exits. Audio, files and metrics stay in the unlocked user session. Use an updated StackLink Host. A service-mode Host has clipboard sharing off.\n\nKeep the default install location and uncheck Run Deskflow at the end.":
     "Stop sign-in input and remove the protected pairing copy? The normal desktop app will resume. Deskflow will remain installed.",
     "StackLink   /   Windows sign-in",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
   changing=true;
   bool resume=running;
   Stop();
   Enabled=false;
   try{
     if(enable){File.WriteAllText(role,master?"server":"client");SignIn.Install();}
     var info=new ProcessStartInfo(Application.ExecutablePath,(enable?"--enable-input ":"--disable-input ")+SignIn.User()){UseShellExecute=true,Verb="runas"};
     using(var p=Process.Start(info)){p.WaitForExit();if(p.ExitCode!=0)throw new Exception("Service setup did not finish.");}
   }catch(Exception e){MessageBox.Show(e.Message,"StackLink");}
   finally{
    Enabled=true;changing=false;RefreshSignIn();if(resume||serviceMode)StartEngine();
   }
 }
 DateTime recoverAt=DateTime.MaxValue,lastTick=DateTime.UtcNow;
 int missingInput,serviceRetries;
 bool receivedPulse;
 void ScheduleRecovery(){
  if(running && !changing && !exiting && recoverAt==DateTime.MaxValue)
   recoverAt=DateTime.UtcNow.AddSeconds(3);
 }
 void PowerChanged(object sender,Microsoft.Win32.PowerModeChangedEventArgs e){
  if(e.Mode!=Microsoft.Win32.PowerModes.Resume||exiting||!IsHandleCreated)return;
  BeginInvoke((MethodInvoker)ScheduleRecovery);
 }
 void SessionChanged(object sender,Microsoft.Win32.SessionSwitchEventArgs e){
   var r=e.Reason;
   if(exiting||!IsHandleCreated)return;
   bool pause=r==Microsoft.Win32.SessionSwitchReason.SessionLock||r==Microsoft.Win32.SessionSwitchReason.RemoteDisconnect||r==Microsoft.Win32.SessionSwitchReason.ConsoleDisconnect||r==Microsoft.Win32.SessionSwitchReason.SessionLogoff;
   bool resume=r==Microsoft.Win32.SessionSwitchReason.SessionUnlock||r==Microsoft.Win32.SessionSwitchReason.SessionLogon;
   if(!pause&&!resume)return;
   BeginInvoke((MethodInvoker)delegate{
    if(exiting)return;
    locked=pause;
    if(locked){
     GuardClipboard(false);CloseBridge();sound.Text="Desktop sharing paused";
    }else if(running)ScheduleRecovery();
   });
 }
 DateTime clipboardAt=DateTime.MaxValue;
 void GuardClipboard(bool ready){
   if(!master||serviceMode||!running)return;
   if(!ready)clipboardAt=DateTime.MaxValue;
   if(ready==clipboardReady)return;
   if(ready){
    if(clipboardAt==DateTime.MaxValue)clipboardAt=DateTime.UtcNow.AddSeconds(3);
    return;
   }
   clipboardReady=false;
   KillEngine();
   StartEngine();
 }
 void Audit(string message){
   try{
    var path=Path.Combine(home,"desktop.log");
    if(File.Exists(path)&&new FileInfo(path).Length>131072)File.WriteAllText(path,"");
    File.AppendAllText(path,DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+"  "+message+Environment.NewLine);
   }catch(IOException){}catch(UnauthorizedAccessException){}
 }
 void Diagnostics(){
  string text="Input connections   /   "+(running?inputSummary:"Stopped")+"\r\n";
  text+="Desktop helper   /   "+(bridge!=null&&!bridge.HasExited?"Running":"Paused or stopped")+"\r\n";
  text+="\r\nIf input is missing, check the other PC is awake and use Re-sync.\r\nFor missing audio, check both audio toggles and the output device.\r\nRetry interrupted file transfers after both desktops reconnect.\r\n";
  foreach(string name in new[]{"diagnostics.log","desktop.log","helper-crash.log"}){
   string path=Path.Combine(home,name);
   try{
    if(!File.Exists(path))continue;
    var lines=File.ReadAllLines(path);
    if(lines.Length>0)text+="\r\n"+name+"\r\n"+string.Join("\r\n",lines.Skip(Math.Max(0,lines.Length-24)))+"\r\n";
   }catch(IOException){}
  }
  using(var d=new Form{Text="StackLink   /   Diagnostics",ClientSize=new Size(680,440),StartPosition=FormStartPosition.CenterParent,BackColor=BackColor,Padding=new Padding(16)}){
   d.Controls.Add(new TextBox{Dock=DockStyle.Fill,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,BackColor=panel,ForeColor=ink,Font=new Font("Consolas",10),Text=text});
   d.ShowDialog(this);
  }
 }
 string inputSummary="Checking",viewMode="";
 void ReportView(){
   var next=Visible && WindowState!=FormWindowState.Minimized && (pages[3].Visible || pages[2].Visible)?"view on":"view off";
   if(viewMode!=next){Send(next);viewMode=next;}
 }
 void KillEngine(){
  if(engine!=null){if(!engine.HasExited){engine.Kill();engine.WaitForExit(3000);}engine.Dispose();engine=null;}
 }

 static string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"StackLink");
 static string role=Path.Combine(home,"role");
 Process engine;
 bool master;
 RadioButton masterButton,slaveButton;
 CheckBox audio;
 Label target;
 string ChooseDestination(){
  using(var dialog=new Form{Text="Send to which PC?",StartPosition=FormStartPosition.CenterParent,ClientSize=new Size(390,235),BackColor=BackColor,ForeColor=ink,Font=Font,MinimizeBox=false,MaximizeBox=false,FormBorderStyle=FormBorderStyle.FixedDialog}){
   var list=new ListBox{Left=16,Top=16,Width=358,Height=155,BackColor=panel,ForeColor=ink,BorderStyle=BorderStyle.None,IntegralHeight=false};
   var ids=new System.Collections.Generic.List<string>();
   foreach(var item in rows){
    ids.Add(item.Key);list.Items.Add(item.Value[0].Text+"   ("+item.Key+")");
   }
   var send=new Button{Text="Send",Left=199,Top=181,Width=175,Height=39,BackColor=mint,ForeColor=onAccent,FlatStyle=FlatStyle.Flat,Enabled=false,DialogResult=DialogResult.OK};
   var cancel=new Button{Text="Cancel",Left=16,Top=181,Width=170,Height=39,BackColor=buttonFill,ForeColor=onButton,FlatStyle=FlatStyle.Flat,DialogResult=DialogResult.Cancel};
   list.SelectedIndexChanged+=delegate{send.Enabled=list.SelectedIndex>=0;};
   list.DoubleClick+=delegate{if(send.Enabled)send.PerformClick();};
   dialog.Controls.AddRange(new Control[]{list,send,cancel});dialog.AcceptButton=send;dialog.CancelButton=cancel;
   return dialog.ShowDialog(this)==DialogResult.OK?ids[list.SelectedIndex]:null;
  }
 }
 Panel devices=new Panel{Left=26,Top=115,Width=514,Height=266,AutoScroll=true};
 System.Collections.Generic.Dictionary<string,Label[]> rows=new System.Collections.Generic.Dictionary<string,Label[]>();
 void Device(string text){
  var v=text.Split('\t');
  if(v.Length!=3)return;
  Label[] row;
  if(!rows.TryGetValue(v[0],out row)){
   int y=rows.Count*72-devices.VerticalScroll.Value;
   row=new[]{Line(v[1],y,10,mint,true),Line(v[2],y+26,11,ink)};
   foreach(var label in row){label.Left=0;label.AutoEllipsis=true;devices.Controls.Add(label);}
   rows.Add(v[0],row);
  }
  row[0].Text=v[1];row[1].Text=v[2];
 }
 string computer=System.Net.Dns.GetHostName();
 RadioButton Segment(string text,int x,bool selected){
  var b=new RadioButton{Text=text,AccessibleName=text,Left=x,Top=57,Height=43,Width=244,
   Checked=selected,Appearance=Appearance.Button,AutoSize=false,FlatStyle=FlatStyle.Flat,
   BackColor=panel,ForeColor=ink,TextAlign=ContentAlignment.MiddleCenter,UseVisualStyleBackColor=false};
  b.FlatAppearance.BorderSize=0;
  Host.Controls.Add(b);return b;
 }
 void PaintRole(){
  foreach(var b in new[]{masterButton,slaveButton}){
    var fill=b.Checked?mint:buttonFill;
    b.BackColor=fill;b.FlatAppearance.CheckedBackColor=fill;
    b.FlatAppearance.MouseOverBackColor=b.Checked?mint:hover;
    b.ForeColor=b.Checked?onAccent:onButton;
  }
  audio.Text=master?"Receive audio from all Clients":"Send this PC's audio to the Host";
 }
 void SelectRole(object sender,EventArgs e){
  if(!((RadioButton)sender).Checked || master==masterButton.Checked)return;
  master=masterButton.Checked;
  PaintRole();
  if(running)ResetAll();
  else File.WriteAllText(role,master?"server":"client");
 }
 Label state;
 Button toggle;
 bool running=false;
 int countdown;
 string error="";
 Color ink=Color.FromArgb(233,241,250), mint=Color.FromArgb(99,225,192), panel=Color.FromArgb(38,52,71);
 Color onButton,onAccent,buttonFill,heading,hover;
 int selectedPage;
 Button themes;
 public class ThemeData { public System.Collections.Generic.Dictionary<string,string> colors {get;set;} }
 void ApplyTheme(){
  var path=Path.Combine(home,"theme.json");
  Color bg=Color.FromArgb(17,26,40);
  ink=onButton=Color.FromArgb(233,241,250);mint=heading=Color.FromArgb(99,225,192);
  buttonFill=panel=Color.FromArgb(38,52,71);hover=Color.FromArgb(53,73,96);onAccent=bg;
  try{
   if(File.Exists(path)){
    var colors=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<ThemeData>(File.ReadAllText(path)).colors;
    var palette=new[]{"bg","text","button","accent","onButton","onAccent","heading","surface","hover"}.Select(k=>{
     if(!System.Text.RegularExpressions.Regex.IsMatch(colors[k],"^#[a-fA-F0-9]{6}$"))throw new FormatException();
     return ColorTranslator.FromHtml(colors[k]);
    }).ToArray();
    bg=palette[0];ink=palette[1];buttonFill=palette[2];mint=palette[3];onButton=palette[4];onAccent=palette[5];heading=palette[6];panel=palette[7];hover=palette[8];
   }
  }catch(Exception){Audit("Using default theme");}
  SuspendLayout();BackColor=bg;ForeColor=ink;
  PaintChildren(this);PaintRole();SelectPage(selectedPage);ResumeLayout();
 }
 void PaintChildren(Control parent){
  foreach(Control c in parent.Controls){
   if(c is Panel){c.BackColor=BackColor;PaintChildren(c);}
   else if(c is Button){
    var b=(Button)c;
    bool active=(string)b.Tag=="accent";
    b.BackColor=active?mint:buttonFill;b.ForeColor=active?onAccent:onButton;
    b.FlatAppearance.MouseOverBackColor=active?mint:hover;
    b.FlatAppearance.MouseDownBackColor=b.BackColor;
   }else if(c is ListBox || c==target){c.BackColor=panel;c.ForeColor=ink;}
   else if(c is Label || c is CheckBox){c.ForeColor=(string)c.Tag=="heading"?heading:ink;c.BackColor=BackColor;}
  }
 }
 Label Line(string value,int top,int size,Color color,bool bold=false){
  Label l=new Label{Text=value,ForeColor=color,Left=26,Top=top,Width=490,Height=size>=18?38:22,UseMnemonic=false,Font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular)};
  if(color==mint){l.Tag="heading";if(heading!=Color.Empty)l.ForeColor=heading;}
  Host.Controls.Add(l);return l;
 }
 Button ActionButton(string title,int x,Color bg,Color fg,EventHandler handler){
  Button b=new Button{Text=title,Left=x,Top=151,Width=239,Height=44,BackColor=bg,ForeColor=fg,FlatStyle=FlatStyle.Flat};
  if(bg==mint)b.Tag="accent";
  b.FlatAppearance.BorderSize=0;b.Click+=handler;Host.Controls.Add(b);return b;
 }

 NotifyIcon tray;
 Process bridge;
 bool exiting;
 Label local,sound,file;
 void RestoreApp(){
  Show(); WindowState=FormWindowState.Normal; Activate();
 }
 void Send(string s){
  try{if(bridge!=null&&!bridge.HasExited)bridge.StandardInput.WriteLine(s);}catch(IOException){}
 }
 string receipt="";
 DateTime lastPulse,lastReset,syncStarted,noticeUntil;
 bool awaitingSync;
 DisplayInfo[] paired=new DisplayInfo[0];
 System.Collections.Generic.HashSet<string> confirmations=new System.Collections.Generic.HashSet<string>();
 void LaunchBridge(){
  lastPulse=DateTime.UtcNow;receivedPulse=false;missingInput=0;
  try{paired=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<DisplayInfo[]>(File.ReadAllText(Path.Combine(home,"devices.json"))).Skip(1).ToArray();}
  catch{paired=new DisplayInfo[0];}
  var path=Application.StartupPath;
  var info=new ProcessStartInfo(Path.Combine(path,@"runtime\python.exe"),"-I -u -X utf8 \""+Path.Combine(path,"bridge.py")+"\""){
    WorkingDirectory=path,UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,StandardOutputEncoding=System.Text.Encoding.UTF8};
  if(!master)info.EnvironmentVariables["STACKLINK_RECEIPT"]=receipt;
  bridge=new Process{StartInfo=info};
  bridge.OutputDataReceived+=(o,e)=>{
   if(e.Data==null||exiting||!IsHandleCreated)return;
   var fields=e.Data.Split(new char[]{' '},2); if(fields.Length<2)return;
   try{BeginInvoke((MethodInvoker)delegate{
    if(o!=bridge||locked)return;
    if(fields[0]=="pulse"){lastPulse=DateTime.UtcNow;receivedPulse=true;return;}
    if(fields[0]=="recover"){if(!master)ScheduleRecovery();return;}
    if(fields[0]=="synced"){confirmations.Add(fields[1]);return;}
    if(fields[0]=="syncstatus")return;
    if(fields[0]=="resync"){
     if(!master && running && !changing && fields[1]!=receipt &&
        System.Text.RegularExpressions.Regex.IsMatch(fields[1],"^[a-f0-9]{32}$")){
      receipt=fields[1];ResetAll();
     }
     return;
    }
    if(fields[0]=="desktops"){GuardClipboard(fields[1]=="ready");return;}
    if(fields[0]=="name"){return;}
    if(fields[0]=="device"){Device(fields[1]);return;}
    if(master && fields[0]=="sound")return;
    Label l=fields[0]=="local"?local:fields[0]=="sound"?sound:file;
    l.Text=fields[1];});}catch(InvalidOperationException){}
  };
  bridge.Start();bridge.BeginOutputReadLine();viewMode="";ReportView();
 }
 void CloseBridge(){
  if(bridge==null)return;
  if(!bridge.HasExited){
   try{bridge.StandardInput.Close();}catch(IOException){}
   if(!bridge.WaitForExit(4300)){Audit("Helper stop timed out");try{bridge.Kill();}catch(InvalidOperationException){}bridge.WaitForExit(1000);}
  }
  if(bridge.HasExited && bridge.ExitCode!=0)Audit("Helper exit 0x"+bridge.ExitCode.ToString("X8"));
  bridge.Dispose();bridge=null;
 }
 EventWaitHandle reopen=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\StackLinkOpen");
 void Extras(){
  var menu=new ContextMenuStrip();
  menu.Items.Add("Open StackLink",null,delegate{RestoreApp();});
  menu.Items.Add("Re-sync",null,delegate{ResetAll(true);});
  menu.Items.Add("Exit",null,delegate{exiting=true;Close();});
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
   tray=new NotifyIcon{Icon=Icon,Text="StackLink  |  "+computer.Substring(0,Math.Min(48,computer.Length)),ContextMenuStrip=menu,Visible=true};
  tray.DoubleClick+=delegate{RestoreApp();};
  Resize+=delegate{if(WindowState==FormWindowState.Minimized)Hide();};
  FormClosing+=(s,e)=>{
   if(!exiting&&e.CloseReason!=CloseReason.WindowsShutDown&&e.CloseReason!=CloseReason.ApplicationExitCall){e.Cancel=true;Hide();return;}
   Microsoft.Win32.SystemEvents.SessionSwitch-=SessionChanged;
   Microsoft.Win32.SystemEvents.PowerModeChanged-=PowerChanged;
   exiting=true;tray.Visible=false;tray.Dispose();Stop();CloseBridge();
  };
  audio=new CheckBox{Text="Audio",Checked=!File.Exists(Path.Combine(home,"audio-off")),Left=26,Top=339,Width=270,Height=29};
  PaintRole();
  masterButton.CheckedChanged+=SelectRole;
  slaveButton.CheckedChanged+=SelectRole;
  audio.CheckedChanged+=delegate{if(!running){string path=Path.Combine(home,"audio-off");if(audio.Checked)File.Delete(path);else File.WriteAllText(path,"");} Send(audio.Checked?"on":"off");}; Host.Controls.Add(audio);
  sound=Line(master?"0 clients connected":"Waiting for audio",372,10,ink);
  sound.Width=270;sound.AutoEllipsis=true;
  updateButton=ActionButton("Check for updates",302,panel,mint,delegate{CheckUpdates(true);});
  updateButton.SetBounds(302,333,214,36);
  updateButton.Font=new Font("Segoe UI",10);
  updateNote=Line("",373,9,ink);
  updateNote.SetBounds(297,373,224,22);
  updateNote.TextAlign=ContentAlignment.MiddleCenter;
  updateNote.Text="StackLink "+InstalledVersion();
  Host=pages[1];
  Line("Send files",24,11,mint,true);
  target=Line("Drop files or folders here to choose a PC",60,11,mint,true);
  target.Height=112;target.BackColor=panel;target.TextAlign=ContentAlignment.MiddleCenter;
  AllowDrop=true;
  DragEnter+=(s,e)=>{if(e.Data.GetDataPresent(DataFormats.FileDrop)){SelectPage(1);e.Effect=DragDropEffects.Copy;}};
  DragDrop+=(s,e)=>{
    var paths=e.Data.GetData(DataFormats.FileDrop) as string[];
    if(!running){file.Text="Start StackLink before sending.";return;}if(rows.Count==0){file.Text="Waiting for paired PCs";return;}
    string dest=ChooseDestination();
    if(dest!=null&&paths!=null)foreach(var p in paths)Send("drop "+dest+" "+Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(p)));
  };
  file=Line("Ready for transfers",187,10,ink);
  var open=ActionButton("Open inbox",26,panel,ink,delegate{
    var dest=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),@"Downloads\StackLink");
    Directory.CreateDirectory(dest);Process.Start("explorer.exe","\""+dest+"\"");
  });
  open.Top=343;open.Width=490;
  Line("Inbox",241,11,mint,true);
  Line(@"Downloads\StackLink",277,11,ink);
  Line("Received files and folders are saved here.",305,10,ink);
  Host=pages[2];
  Line("Monitor arrangement",24,11,mint,true);
  monitorList=new ListBox{Left=26,Top=62,Width=490,Height=162,IntegralHeight=false,BackColor=panel,ForeColor=ink,BorderStyle=BorderStyle.None,Font=new Font("Segoe UI",11),HorizontalScrollbar=true};
  Host.Controls.Add(monitorList);
  Line("Arrange displays on the Host. Add PCs from Main.",242,10,ink);
  monitorHint=Line("",276,10,ink);monitorHint.Height=52;
  arrange=ActionButton("Edit monitor layout",26,mint,BackColor,delegate{Edit(true);});
  arrange.Top=343;arrange.Width=490;
  Host=pages[0];

  Shown+=delegate{if(Array.IndexOf(Environment.GetCommandLineArgs(),"--tray")>=0)Hide();};
 }
 Button updateButton;
 Label updateNote;
 bool checkingUpdate;
 string pendingVersion;
 static string InstalledVersion(){
  try{return File.ReadAllText(Path.Combine(Application.StartupPath,"VERSION")).Trim();}
  catch(IOException){return "unknown";}
 }
 static string RunUpdate(string args){
  try{
   var path=Application.StartupPath;
   var info=new ProcessStartInfo(Path.Combine(path,@"runtime\python.exe"),"-I -X utf8 \""+Path.Combine(path,"updater.py")+"\" "+args){
    WorkingDirectory=path,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true};
   using(var p=Process.Start(info)){
    var value=p.StandardOutput.ReadToEnd().Trim();
    p.WaitForExit();return p.ExitCode==0?value:"error";
   }
  }catch(Exception){return "error";}
 }
 static bool ApplyUpdate(bool start,bool hidden){
  return RunUpdate("install "+Process.GetCurrentProcess().Id+(start?" --start":" --stopped")+(hidden?" --tray":""))=="restart";
 }
 void CheckUpdates(bool manual){
  if(checkingUpdate||exiting||changing||locked)return;
  if(pendingVersion!=null){
   if(!manual)return;
   if(openEditor!=null){MessageBox.Show(this,"Close pairing or the layout editor first.","StackLink");return;}
   if(MessageBox.Show(this,"Restart StackLink to install "+pendingVersion+"? Finish file transfers first. Sharing will pause briefly.","StackLink update",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
   Enabled=false;updateNote.Text="Preparing restart…";Refresh();
   if(ApplyUpdate(running,false)){exiting=true;Close();return;}
   Enabled=true;pendingVersion=null;updateButton.Text="Check for updates";updateNote.Text="Install failed. Check again.";return;
  }
  checkingUpdate=true;updateButton.Enabled=false;updateButton.Text="Checking GitHub…";
  ThreadPool.QueueUserWorkItem(delegate{
   string result=RunUpdate(manual?"check --manual":"check");
   try{
    BeginInvoke((MethodInvoker)delegate{
     if(exiting)return;
     checkingUpdate=false;updateButton.Enabled=true;updateButton.Text="Check for updates";
     if(result.StartsWith("ready ")){
      pendingVersion=result.Substring(6);updateButton.Text="Update now • "+pendingVersion;
      updateNote.Text="Installs at next launch";
     }else updateNote.Text=result=="current"?"Up to date • "+InstalledVersion():result=="failed"?"Update failed. Retry manually.":"Check failed. Try again later.";
    });
   }catch(InvalidOperationException){}
  });
 }
 void Edit(bool layout,bool theme=false){
  if((serviceMode&&!theme)||openEditor!=null)return;
  var editor=openEditor=Setup(layout,theme);
  themes.Enabled=arrange.Enabled=pairPC.Enabled=signin.Enabled=false;
  editor.Exited+=delegate{if(!exiting && IsHandleCreated)BeginInvoke((MethodInvoker)delegate{
   editor.Dispose();openEditor=null;themes.Enabled=signin.Enabled=true;
   if(theme)ApplyTheme();
   RefreshSignIn();RefreshMonitors();
  });};
  editor.EnableRaisingEvents=true;
 }
 static Process Setup(bool layout=false,bool theme=false){
  string path=Application.StartupPath;
  return Process.Start(new ProcessStartInfo(Path.Combine(path,@"runtime\python.exe"),"-I -X utf8 \""+Path.Combine(path,"setup.py")+"\""+(theme?" --themes":layout?" --layout":"")){UseShellExecute=false,CreateNoWindow=true});
 }
 void ResetAll(bool userRequest=false){
  if(changing)return;
  Stop();foreach(var pair in rows.Values)foreach(var label in pair)label.Dispose();devices.Controls.Clear();rows.Clear();StartEngine();
  lastReset=DateTime.UtcNow;noticeUntil=DateTime.MinValue;
  if(master && userRequest && running && bridge!=null){
   confirmations.Clear();syncStarted=DateTime.UtcNow;awaitingSync=true;
   state.Text="Reconnecting paired PCs…";Send("resync");
  }
 }

 Panel[] pages=new Panel[4];
 Button[] tabs=new Button[4];
 Control Host;
 Label monitorHint;
 ListBox monitorList;
 public class DisplayInfo {public double rowOffset{get;set;} public bool autoInches{get;set;} public string ip{get;set;} public bool fixedSize{get;set;} public double inches{get;set;} public string name{get;set;} public int[] size{get;set;} public int x{get;set;} public int y{get;set;}}
 void RefreshMonitors(){
  monitorList.Items.Clear();
  try{
   var cards=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<DisplayInfo[]>(File.ReadAllText(Path.Combine(home,"devices.json")));
   var cache=Path.Combine(home,"screens.json");
   var live=new System.Collections.Generic.Dictionary<string,string>();
   try{if((DateTime.UtcNow-File.GetLastWriteTimeUtc(cache)).TotalSeconds<16)live=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,string>>(File.ReadAllText(cache));}catch{}
   foreach(var c in cards.OrderBy(c=>c.y).ThenBy(c=>c.x))
   {
    string mode;
    if(!c.fixedSize && live.TryGetValue(c.ip,out mode) && System.Text.RegularExpressions.Regex.IsMatch(mode,@"^[0-9]{3,5}x[0-9]{3,5}$")){
     var parts=mode.Split('x');int width=int.Parse(parts[0]),height=int.Parse(parts[1]);
     if(width>=100&&height>=100&&width<=65536&&height<=65536)c.size=new[]{width,height};
    }
    int w=c.size[0],h=c.size[1],a=w,b=h;
    while(b!=0){int rem=a%b;a=b;b=rem;}
    string detectedInches;
    double measured;
    if((c.inches==0||c.autoInches) && live.TryGetValue(c.ip+"-diag",out detectedInches) && double.TryParse(detectedInches,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out measured))c.inches=measured;
    string diagonal=c.inches>0?" • "+c.inches.ToString("0.##")+" in":"";
    monitorList.Items.Add(String.Format("  {0}   /   {1} × {2} • {3}:{4}{5}   /   C{6} R{7}",c.name,w,h,w/a,h/a,diagonal,c.x+1,c.y+1+c.rowOffset));
   }
  }catch{monitorList.Items.Add("Layout unavailable");}
  monitorHint.Text=serviceMode?"Disable lock screen access on Main to edit this layout.":"After saving changes, select Re-sync on Main.";
 }
 void SelectPage(int index){
  selectedPage=index;
  for(int i=0;i<4;i++){
   pages[i].Visible=i==index;
   tabs[i].BackColor=i==index?mint:buttonFill;
   tabs[i].ForeColor=i==index?onAccent:onButton;
   tabs[i].FlatAppearance.MouseOverBackColor=i==index?mint:hover;
   tabs[i].FlatAppearance.MouseDownBackColor=tabs[i].BackColor;
  }
  if(index==2)RefreshMonitors();
 }
 protected override bool ProcessCmdKey(ref Message m,Keys keys){
  if(keys==(Keys.Control|Keys.Tab)||keys==(Keys.Control|Keys.Shift|Keys.Tab)){
   int i=Array.FindIndex(pages,p=>p.Visible);
   int n=(i+((keys&Keys.Shift)==0?1:3))%4;
   SelectPage(n);tabs[n].Focus();return true;
  }
  return base.ProcessCmdKey(ref m,keys);
 }
 StackLink(bool start){
  Text="StackLink   /   "+computer; BackColor=Color.FromArgb(17,26,40);ForeColor=ink;
  Font=new Font("Segoe UI",11);ClientSize=new Size(542,522);Host=this;
  FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
  Line("StackLink",10,19,ink,true).Width=165;
  state=Line("",60,10,mint,true);
  state.SetBounds(177,20,223,23);state.TextAlign=ContentAlignment.MiddleRight;state.AutoEllipsis=true;
  themes=ActionButton("Themes",414,panel,ink,delegate{Edit(false,true);});
  themes.SetBounds(414,13,102,36);
  string[] names={"Main","File Transfers","Monitors","Hardware Info"};
  int[] widths={85,135,112,146};
  int left=26;
  for(int i=0;i<4;i++){
   int index=i;
   var tab=ActionButton(names[i],left,panel,ink,delegate{SelectPage(index);});
   tab.Font=new Font("Segoe UI",10,FontStyle.Bold);
   tab.SetBounds(left,65,widths[i],41);left+=widths[i]+4;tabs[i]=tab;
   pages[i]=new Panel{Left=0,Top=108,Width=542,Height=414,Visible=false};
   Controls.Add(pages[i]);
  }
  Host=pages[3];
  Line(computer+"    /    This PC",43,10,mint,true);
  local=Line("Measuring…",69,11,ink);
  Host.Controls.Add(devices);
  devices.Height=227;
  ActionButton("Diagnostics",26,panel,mint,delegate{Diagnostics();}).SetBounds(26,351,490,42);
  Host=pages[0];
  Line(computer+"    /    This PC",24,11,mint,true);
  master=!(File.Exists(role)&&File.ReadAllText(role).Trim()=="client");
  masterButton=Segment("Host",26,master);
  slaveButton=Segment("Client",272,!master);
  Line("Use one Host. The keyboard follows the pointer.",111,10,ink);
  toggle=ActionButton("Start",26,mint,BackColor,delegate{if(running)Stop();else StartEngine();});
  ActionButton("Re-sync",277,panel,ink,delegate{ResetAll(true);});
  Extras();
  signin=ActionButton("Enable lock screen access",26,panel,mint,delegate{ChangeSignIn();});
  pairPC=ActionButton("Pair PCs",26,panel,mint,delegate{Edit(false);});
  pairPC.SetBounds(26,222,239,44);
  signin.SetBounds(277,222,239,44);
  serviceInfo=Line("",288,10,ink);ApplyTheme();
  RefreshSignIn();
  Microsoft.Win32.SystemEvents.SessionSwitch+=SessionChanged;
  Microsoft.Win32.SystemEvents.PowerModeChanged+=PowerChanged;
  var timer=new System.Windows.Forms.Timer{Interval=1000};timer.Tick+=delegate{UpdateStatus();};timer.Start();
  if(start)StartEngine();
  var updates=new System.Windows.Forms.Timer{Interval=6000};
  updates.Tick+=delegate{updates.Interval=21600000;CheckUpdates(false);};
  updates.Start();
 }
 void Stop(){
  clipboardAt=DateTime.MaxValue;running=false;clipboardReady=false;awaitingSync=false;recoverAt=DateTime.MaxValue;missingInput=serviceRetries=0;
  KillEngine();CloseBridge();sound.Text=master?"Sharing stopped":"Audio stopped";local.Text="Paused";foreach(var row in rows.Values)row[1].Text="Paused";
  toggle.Text="Start";state.Text="Stopped";
 }
 void StartEngine(){
  try{
   string m=master?"server":"client";
   string cfg=Path.Combine(home,"pair.conf");
   if(!File.Exists(cfg)||!File.Exists(Path.Combine(home,"tls","local.pem")))throw new Exception("Pairing files missing");
   File.WriteAllText(role,m);
   if(serviceMode){
    if(!SignIn.Owned())throw new Exception("Check Deskflow service");
    if(!SignIn.Active()){
     if(serviceRetries++>=12)throw new Exception("Check Deskflow service");
     running=true;toggle.Text="Stop desktop sharing";state.Text="Waiting for sign-in service";
     recoverAt=DateTime.UtcNow.AddSeconds(5);return;
    }
    serviceRetries=0;
    running=true;toggle.Text="Stop desktop sharing";if(!locked&&bridge==null)LaunchBridge();return;
   }
   if(master&&!clipboardReady){
    var protectedCfg=Path.Combine(home,"input-only.conf");
    var text=System.Text.RegularExpressions.Regex.Replace(File.ReadAllText(cfg),@"(?im)^enableClipboard=.*$","enableClipboard=false");
    if(!text.Contains("enableClipboard=false"))throw new Exception("Check clipboard config");
    File.WriteAllText(protectedCfg,text);cfg=protectedCfg;
   }
   var info=new ProcessStartInfo(Path.Combine(Application.StartupPath,@"engine\deskflow-core.exe"),m+" --settings \""+cfg+"\""){
    UseShellExecute=false,CreateNoWindow=true,RedirectStandardError=true,RedirectStandardOutput=true};
   error="";
   engine=new Process{StartInfo=info};
   engine.ErrorDataReceived+=(s,e)=>{if(e.Data!=null&&e.Data.Contains("ERROR"))error=e.Data;};
   engine.Start();engine.BeginOutputReadLine();engine.BeginErrorReadLine();
   running=true;if(!locked&&bridge==null)LaunchBridge();countdown=5;toggle.Text="Stop";state.Text="Connecting…";
  }catch(Exception e){running=false;toggle.Text="Start";state.Text=e.Message;}
 }
 int displayTick;
 void UpdateStatus(){
  if(pages[2].Visible && ++displayTick%4==0)RefreshMonitors();
  if(changing)return;
  if(reopen.WaitOne(0))RestoreApp();
  var now=DateTime.UtcNow;
  if(bridge!=null)ReportView();
  if(master&&running&&!locked&&!serviceMode&&now>=clipboardAt&&bridge!=null&&!bridge.HasExited){
   clipboardAt=DateTime.MaxValue;clipboardReady=true;KillEngine();StartEngine();
  }
  if((now-lastTick).TotalSeconds>10)ScheduleRecovery();
  lastTick=now;
  if(running&&!locked&&now>=recoverAt){
   recoverAt=DateTime.MaxValue;
   if(serviceRetries>0)StartEngine();
   else ResetAll();
   return;
  }
  if(running && !master && !locked && recoverAt==DateTime.MaxValue && bridge!=null && !bridge.HasExited &&
     (DateTime.UtcNow-lastPulse).TotalSeconds>30 && (DateTime.UtcNow-lastReset).TotalSeconds>45){
   // A stalled helper cannot receive a request. Restart only desktop sharing.
   lastReset=DateTime.UtcNow;CloseBridge();LaunchBridge();
  }
  if(running&&!locked&&bridge!=null&&bridge.HasExited){CloseBridge();GuardClipboard(false);if(bridge==null)LaunchBridge();}
  if(!running)return;
  if(!serviceMode&&engine.HasExited){
   if(countdown==5)Audit("Input engine exited "+engine.ExitCode);
   state.Text="Retrying in "+countdown+"s  •  Check the other PC";
   if(countdown--<=0){engine.Dispose();engine=null;StartEngine();}return;
  }
  try{
   var online=IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpConnections()
    .Where(c=>c.State==TcpState.Established && (master?c.LocalEndPoint.Port:c.RemoteEndPoint.Port)==24842)
    .Select(c=>c.RemoteEndPoint.Address.ToString()).ToArray();
   var summary=string.Join(", ",paired.Select(p=>p.name+(online.Contains(p.ip)?" online":" offline")));
   if(summary!=inputSummary){inputSummary=summary;Audit("Input: "+summary);}
   if(master){
    int count=paired.Select(p=>p.ip).Intersect(online).Count();
    sound.Text=count+(count==1?" client connected":" clients connected");
   }
   if(!master && !locked && receivedPulse && (now-lastPulse).TotalSeconds<7 && online.Length==0){
    if(++missingInput>=12 && (now-lastReset).TotalSeconds>45){
     lastReset=now;missingInput=0;
     if(!serviceMode){Audit("Retrying local input only");KillEngine();StartEngine();}
     else if(!SignIn.Active()){Audit("Waiting for sign-in service");ScheduleRecovery();}
     else state.Text="Waiting for sign-in input";
    }
   }else missingInput=0;
   var pending=paired.Where(p=>!online.Contains(p.ip)||(awaitingSync&&!confirmations.Contains(p.ip))).ToArray();
   state.AutoEllipsis=true;
   if(awaitingSync && (DateTime.UtcNow-syncStarted).TotalSeconds>120){
    awaitingSync=false;noticeUntil=DateTime.UtcNow.AddSeconds(15);state.Text="No reply from "+string.Join(", ",pending.Select(p=>p.name));return;
   }
   if(awaitingSync && pending.Length==0 && paired.Length>0){
    awaitingSync=false;noticeUntil=DateTime.UtcNow.AddSeconds(12);state.Text="All paired PCs reconnected";return;
   }
   if(DateTime.UtcNow<noticeUntil && (pending.Length==0||state.Text.StartsWith("No reply")))return;
   state.Text=master && pending.Length>0?(awaitingSync?"Re-syncing ":"Waiting for ")+string.Join(", ",pending.Select(p=>p.name)):
     (online.Length>0?"":"Waiting for peer");
   if(online.Length==0&&error.Contains("fingerprint"))state.Text="Certificate mismatch";
  }catch{state.Text="Connection check unavailable";}
 }
 [STAThread] static void Main(string[] args){
  if(args.Length==2&&(args[0]=="--enable-input"||args[0]=="--disable-input")){
    try{SignIn.Change(args[0]=="--enable-input",args[1]);}
    catch(Exception e){MessageBox.Show(e.Message,"StackLink sign-in");Environment.ExitCode=1;}
    return;
  }
  bool ok;using(var guard=new Mutex(true,@"Local\StackLinkPair",out ok)){
   if(!ok){try{EventWaitHandle.OpenExisting(@"Local\StackLinkOpen").Set();}catch(WaitHandleCannotBeOpenedException){}return;}
   Application.EnableVisualStyles();Directory.CreateDirectory(home);
   bool start=Array.IndexOf(args,"--stopped")<0;
   if(File.Exists(Path.Combine(home,"devices.json"))&&Directory.Exists(Path.Combine(home,"updates"))&&ApplyUpdate(start,Array.IndexOf(args,"--tray")>=0))return;
   if(!File.Exists(Path.Combine(home,"devices.json"))){Setup().WaitForExit();if(!File.Exists(Path.Combine(home,"devices.json")))return;}
   Application.Run(new StackLink(start));
  }
 }
}
