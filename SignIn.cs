using System;
using System.IO;
using System.Diagnostics;
using System.ServiceProcess;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Collections.Generic;
using System.Text;

// Setup only. Windows Installer owns the Deskflow service. No StackLink process
// runs as a service, and no user-controlled executable or working path is used by it.
static class SignIn {
 public const string Hash="0CA5668C4731F5477D0B189BDB11196A2CA51281985D9D8C0757BF7F3B782D64";
 public static string Home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"StackLink");
 public static string Root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"Deskflow");
 public static string Dir=Path.Combine(Root,"settings");
 public static string Marker=Path.Combine(Dir,"StackLink.owner");
 public static string User(){return WindowsIdentity.GetCurrent().User.Value;}
 public static bool Enabled(){return File.Exists(Marker);}
 public static bool Owned(){return Enabled()&&File.ReadAllText(Marker)==User();}
 public static bool Active(){
  try{using(var s=new ServiceController("Deskflow"))return s.Status==ServiceControllerStatus.Running;}
  catch{return false;}
 }
 public static string Digest(string file){
  using(var h=SHA256.Create())using(var f=File.OpenRead(file))return BitConverter.ToString(h.ComputeHash(f)).Replace("-","");
 }
 public static string Package(){return Path.Combine(Application.StartupPath,"Deskflow.msi");}
 public static void Install(){
  if(File.Exists(Path.Combine(Root,"deskflow-daemon.exe")))return;
  if(Digest(Package())!=Hash)throw new Exception("Deskflow installer verification failed.");
  MessageBox.Show("Use the default install folder. Clear Run Deskflow when finished. StackLink will manage the input service.","Windows sign-in");
  using(var p=Process.Start(new ProcessStartInfo(Package()){UseShellExecute=true})){
   if(p!=null)p.WaitForExit();
  }
  if(!File.Exists(Path.Combine(Root,"deskflow-daemon.exe")))throw new Exception("Finish installing Deskflow in Program Files first.");
 }
 static string Valid(string text,string pattern){
  if(!Regex.IsMatch(text,@"\A(?:"+pattern+@")\z"))throw new Exception("Invalid pairing profile. Open Pair & arrange and save again.");
  return text;
 }
 static string Value(string[] lines,string key,string pattern){
  return Valid(lines.Single(l=>l.StartsWith(key+"=",StringComparison.Ordinal)).Substring(key.Length+1),pattern);
 }
 public static string Build(string cfg,string layout,string folder,bool server){
  var lines=File.ReadAllLines(cfg);
  const string pc=@"[A-Za-z][A-Za-z0-9_-]{0,30}",ip=@"[0-9]{1,3}(?:\.[0-9]{1,3}){3}";
  string name=Value(lines,"computerName",pc),addr=Value(lines,"interface",ip),remote=Value(lines,"remoteHost",ip);
  if(addr=="0.0.0.0"||remote=="0.0.0.0"||addr==remote)throw new Exception("Check the local and remote addresses.");
  string dir=folder.Replace('\\','/');
  string text="[core]\ncomputerName="+name+"\ninterface="+addr+"\nport=24842\nprocessMode=0\ncoreMode="+(server?"2":"1")+
    "\nenableEnterCommand=false\nenableExitCommand=false\n[client]\nremoteHost="+remote+
    "\n[security]\ncheckPeerFingerprints=true\ntlsEnabled=true\ncertificate="+dir+"/tls/local.pem\n"+
    "[server]\nenableClipboard=false\nclipboardSize=0\nenableHeartbeat=true\nheartbeat=2000\nexternalConfig=true\nexternalConfigFile="+dir+"/layout.conf\n"+
    "[daemon]\nelevate=true\nconfigFile="+dir+"/Deskflow.conf\n";
  foreach(string l in lines.Where(z=>z.StartsWith("name=",StringComparison.Ordinal))){
   string n=Valid(l.Substring(5),pc);
   text+="[computer_"+n+"]\nname="+n+"\n";
  }
  foreach(string l in File.ReadAllLines(layout))
    Valid(l.Trim(),@"(?:section: (?:links|options)|end|"+pc+@":|(?:up|down|left|right)(?:\((?:0,50|50,100)\))? = "+pc+@"(?:\((?:0,50|50,100)\))?)?");
  return text;
 }
 static void SecureFolder(string target){
  var acl=new DirectorySecurity();
  acl.SetAccessRuleProtection(true,false);
  foreach(string sid in new[]{"S-1-5-18","S-1-5-32-544"})
   acl.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(sid),FileSystemRights.FullControl,InheritanceFlags.ContainerInherit|InheritanceFlags.ObjectInherit,PropagationFlags.None,AccessControlType.Allow));
  Directory.CreateDirectory(target,acl);
 }
 static void Write(string file,string value){File.WriteAllText(file,value,new UTF8Encoding(false));}
 static string ReadInput(string f){
  var fi=new FileInfo(f);
  if((fi.Attributes&FileAttributes.ReparsePoint)!=0||fi.Length>131072)throw new Exception("Unexpected profile file.");
  return File.ReadAllText(f);
 }
 public static void Change(bool enable,string owner){
  if(User()!=owner||!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
    throw new Exception("Use the same Windows administrator account as the paired desktop.");
  if(!File.Exists(Path.Combine(Root,"deskflow-daemon.exe"))||(File.GetAttributes(Root)&FileAttributes.ReparsePoint)!=0)
    throw new Exception("The official Deskflow service is missing.");
  using(var sc=new ServiceController("Deskflow")){
   if(enable){
    if(Directory.Exists(Dir))throw new Exception("An existing Deskflow settings directory was found. No settings were overwritten.");
    string cfg=Path.Combine(Home,"pair.conf"),layout=Path.Combine(Home,"layout.conf");
    bool server=ReadInput(Path.Combine(Home,"role")).Trim()=="server";
    string profile=Build(cfg,layout,Dir,server);
    string validatedLayout=String.Join("\n",File.ReadAllLines(layout).Select(l=>Valid(l,@" *(?:section: (?:links|options)|end|[A-Za-z][A-Za-z0-9_-]{0,30}:|(?:up|down|left|right)(?:\((?:0,50|50,100)\))? = [A-Za-z][A-Za-z0-9_-]{0,30}(?:\((?:0,50|50,100)\))?)?")))+"\n";
    string pem=ReadInput(Path.Combine(Home,"tls","local.pem"));
    if(!pem.StartsWith("-----BEGIN CERTIFICATE-----")||!pem.Contains("PRIVATE KEY-----"))throw new Exception("Invalid pairing certificate.");
    string stage=Path.Combine(Root,"StackLink-"+Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(stage);
    try{
     SecureFolder(Path.Combine(stage,"tls"));
     Write(Path.Combine(stage,"tls","local.pem"),pem);
     foreach(string f in new[]{"trusted-servers","trusted-clients"}){
      string pins=ReadInput(Path.Combine(Home,"tls",f)).Trim().Replace("\r","");
      Valid(pins,@"v2:sha256:[a-fA-F0-9]{64}(?:\nv2:sha256:[a-fA-F0-9]{64})*");
      if(f=="trusted-servers"&&pins.Contains("\n"))throw new Exception("Select a single trusted Host.");
      Write(Path.Combine(stage,"tls",f),pins+"\n");
     }
     Write(Path.Combine(stage,"layout.conf"),validatedLayout);
     Write(Path.Combine(stage,"StackLink.owner"),owner);
     Write(Path.Combine(stage,"Deskflow.conf"),profile);
     if(sc.Status!=ServiceControllerStatus.Stopped){sc.Stop();sc.WaitForStatus(ServiceControllerStatus.Stopped,TimeSpan.FromSeconds(25));}
     Directory.Move(stage,Dir);
     sc.Start();sc.WaitForStatus(ServiceControllerStatus.Running,TimeSpan.FromSeconds(20));
    }finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
   }else{
    if(!Owned())throw new Exception("No StackLink-managed profile for this account.");
    if(sc.Status!=ServiceControllerStatus.Stopped){sc.Stop();sc.WaitForStatus(ServiceControllerStatus.Stopped,TimeSpan.FromSeconds(25));}
    foreach(string f in new[]{"tls/local.pem","tls/trusted-clients","tls/trusted-servers","layout.conf","Deskflow.conf","StackLink.owner"})File.Delete(Path.Combine(Dir,f));
    foreach(string path in new[]{Path.Combine(Dir,"tls"),Dir})
     if(Directory.Exists(path)&&!Directory.EnumerateFileSystemEntries(path).Any())Directory.Delete(path,false);
   }
  }
 }
}
