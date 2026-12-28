using System;
using System.Reflection;

[assembly:AssemblyProduct("VALCUT")]
[assembly:AssemblyVersion(AppVersion.Number + ".0")]
[assembly:AssemblyFileVersion(AppVersion.Number + ".0")]

static class AppVersion {
 // Single release number for WPF, update checks and the Windows installer.
 public const string Number = "1.8.1";
 public static readonly Version Current = new Version(Number);
 public const string Brand = "VALCUT " + Number;
}
