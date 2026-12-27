using System;
using System.IO;
using System.Threading;

class TestUpdates {
 static void Reject(Action task){
  try{task();}catch(InvalidDataException){return;}
  throw new Exception("Unsafe release accepted");
 }
 static int Main(string[] args){
  try{
   string sample="{\"tag_name\":\"v1.10.0\",\"assets\":[{\"name\":\"VALCUT-1.10.0-Windows-x64-Setup.exe\",\"size\":3,\"state\":\"uploaded\",\"digest\":\"sha256:"+new string('a',64)+"\"}]}";
   Version current=new Version(1,2,0,0);
   var newer=StableRelease.Parse(sample,current);
   if(!newer.Newer||StableRelease.Parse(sample,new Version(1,10,0,0)).Newer||StableRelease.Parse(sample,new Version(2,0,0,0)).Newer)return 1;
   Reject(()=>StableRelease.Parse(sample.Replace("v1.10.0","v1.10.0-beta"),current));
   Reject(()=>StableRelease.Parse(sample.Replace("v1.10.0","v../setup"),current));
   Reject(()=>StableRelease.Parse(sample.Replace("sha256","md5"),current));
   Reject(()=>StableRelease.Parse(sample.Replace("x64","arm64"),current));
   Reject(()=>StableRelease.Parse(sample.Replace("\"assets\"","\"prerelease\":true,\"assets\""),current));
   Reject(()=>newer.Validate(new MemoryStream(new byte[3])));
   Reject(()=>newer.Validate(new MemoryStream(new byte[1])));
   Console.WriteLine("Version, metadata, platform and file rejection checks passed");
   if(args.Length==0)return 0;
   var rel=StableRelease.Check(new Version(1,0,0),CancellationToken.None);
   Console.WriteLine("Stable v{0} size={1} sha256={2}",rel.VersionText,rel.Bytes,rel.Hash);
   if(!rel.Newer)return 1;
   if(args[0]=="--check")return 0;
   var path=rel.Download(args[0],CancellationToken.None,new Progress<int>());
   Console.WriteLine("Verified download "+path);
   return 0;
  }catch(Exception ex){Console.Error.WriteLine(ex.GetType().Name+" "+ex.Message);return 1;}
 }
}
