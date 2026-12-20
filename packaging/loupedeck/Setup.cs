// Unofficial greycard + Loupedeck+ Windows setup, GPL-3.0-or-later.
// Pack.cs is generated from the verified release and profile by build.py.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Security.Cryptography;
using System.Threading;
using Microsoft.Win32;

internal static class Payload
{
    public static void Require(bool ok, string why)
    {
        if (!ok) throw new InvalidOperationException(why);
    }

    public static string Hash(string path)
    {
        using (var file = File.OpenRead(path))
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    public static void Verify(string path, string expected)
    {
        Require(Hash(path) == expected, "Checksum failed for " + Path.GetFileName(path) + ".");
    }

    public static void ExportProfile(string destination)
    {
        if (!File.Exists(destination))
        {
            string tmp = Unique(Path.GetDirectoryName(destination), ".tmp");
            try
            {
                Extract("profile", tmp, Pack.Profile);
                File.Move(tmp, destination);
            }
            finally { if (File.Exists(tmp)) File.Delete(tmp); }
        }
        Verify(destination, Pack.Profile);
    }

    public static void Extract(string name, string dest, string sha)
    {
        using (var data = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var stream = name == "gui" ? new GZipStream(data, CompressionMode.Decompress) : data)
        using (var output = new FileStream(dest, FileMode.CreateNew, FileAccess.Write))
            stream.CopyTo(output);
        Verify(dest, sha);
    }

    public static string Unique(string dir, string suffix)
    {
        return Path.Combine(dir, "gc-" + Guid.NewGuid().ToString("N") + suffix);
    }

    // Same-volume replacement. Keep the previous file until the final read-back.
    public static void Replace(string target, string oldHash)
    {
        string tmp = Unique(Path.GetDirectoryName(target), ".new");
        string old = tmp + ".bak";
        try
        {
            Extract("gui", tmp, Pack.Gui);
            Verify(target, oldHash);
            File.Replace(tmp, target, old);
            try { Verify(target, Pack.Gui); }
            catch
            {
                Verify(old, oldHash);
                File.Replace(old, target, null);
                throw;
            }
            File.Delete(old);
        }
        finally { if (File.Exists(tmp)) File.Delete(tmp); }
    }
}

internal enum ProfileState { Missing, Ready, Different }

[DataContract]
internal sealed class NativeProfile
{
    [DataMember] public string name { get; set; }
    [DataMember] public string deviceType { get; set; }
    [DataMember] public string applicationName { get; set; }
    [DataMember] public Dial[] macroAdjustments { get; set; }
    [DataContract] public sealed class Dial
    {
        [DataMember] public string displayName { get; set; }
    }

    public static ProfileState Inspect(string dir)
    {
        if (!Directory.Exists(dir)) return ProfileState.Missing;
        bool found = false;
        foreach (string folder in Directory.GetDirectories(dir))
        {
            found = true;
            string path = Path.Combine(folder, "ProfileInfo.json");
            if (!File.Exists(path)) continue;
            try
            {
                using (var f = File.OpenRead(path))
                {
                    var info = (NativeProfile)new DataContractJsonSerializer(typeof(NativeProfile)).ReadObject(f);
                    if (info == null || info.applicationName != "greycard-ui" ||
                        info.deviceType != "Loupedeck15" || info.macroAdjustments == null) continue;
                    var dials = info.macroAdjustments.Where(d => d != null).Select(d => d.displayName).ToArray();
                    // A native import may give the profile a new ID.
                    if (dials.Contains("Exposure") && (info.name == Pack.ProfileId ||
                        new [] { "Contrast", "Temperature", "Midtones", "Vignette",
                                 "Browse photographs", "Brush size" }.All(dials.Contains)))
                        return ProfileState.Ready;
                }
            }
            catch (SerializationException) { }
            catch (IOException) { }
        }
        return found ? ProfileState.Different : ProfileState.Missing;
    }
}

internal class Setup
{
    const string Registration = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\greycard_is1";
    readonly string local;
    readonly Action<string> status;
    public string Message { get; private set; }
    public string Target { get; protected set; }
    public string Store { get { return Path.Combine(local, "greycard-loupedeck"); } }
    public string Profiles { get { return Path.Combine(local,
        @"Logi\LogiPluginService\Applications\Loupedeck15\greycard-ui\Profiles"); } }

    public Setup(Action<string> report)
        : this(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), report) {}

    protected Setup(string root, Action<string> report) { local = root; status = report; }

    // The upstream per-user installer owns registration, associations, the
    // Start menu entry, the CLI, all runtime libraries and the uninstaller.
    protected virtual string Locate(out string registered)
    {
        string dir = null;
        registered = null;
        using (var app = Registry.CurrentUser.OpenSubKey(Registration))
        {
            if (app != null)
            {
                dir = app.GetValue("InstallLocation") as string;
                registered = app.GetValue("DisplayVersion") as string;
                Payload.Require(!String.IsNullOrWhiteSpace(dir) && !String.IsNullOrWhiteSpace(registered),
                                "Incomplete greycard registration. Repair the official installation first.");
            }
        }
        if (dir == null) dir = Path.Combine(local, "Programs", "greycard");
        Payload.Require(Path.IsPathRooted(dir) && dir.IndexOf('"') < 0, "Invalid installation folder.");
        dir = Path.GetFullPath(dir).TrimEnd('\\', '/');
        Payload.Require(dir.Length > 3 && !dir.StartsWith(@"\\") && dir[1] == ':',
                        "A local installation folder is required.");
        Target = Path.Combine(dir, "greycard-ui.exe");
        return dir;
    }

    static void CheckVersion(string text)
    {
        Version version;
        Payload.Require(Version.TryParse(text, out version),
                        "Unrecognized greycard version. Your installation was left in place.");
        Payload.Require(version <= new Version(Pack.Version),
                        "A newer greycard is installed. Use a matching or newer Loupedeck+ setup.");
    }

    static void CheckKnown(string version, string hash)
    {
        CheckVersion(version);
        string expected;
        Payload.Require(hash == Pack.Gui && version == Pack.Version ||
                        Pack.Known.TryGetValue(hash, out expected) && version == expected,
                        "Unrecognized greycard build. Setup will not replace it.");
    }

    static bool MatchesRuntime(string dir)
    {
        return Pack.Runtime.All(kv => File.Exists(Path.Combine(dir, kv.Key)) &&
            Payload.Hash(Path.Combine(dir, kv.Key)) == kv.Value);
    }

    protected virtual void CheckClosed()
    {
        foreach (string name in new [] { "greycard-ui", "greycard" })
            foreach (var p in Process.GetProcessesByName(name))
                using (p) if (!p.HasExited)
                    throw new InvalidOperationException("Close greycard and its command-line tools, then try again.");
    }

    void SaveCopy(string hash)
    {
        string folder = Path.Combine(Store, "Backups", hash);
        Directory.CreateDirectory(folder);
        string backup = Path.Combine(folder, "greycard-ui.exe");
        if (!File.Exists(backup))
        {
            string tmp = Payload.Unique(folder, ".tmp");
            try
            {
                File.Copy(Target, tmp);
                Payload.Verify(tmp, hash);
                File.Move(tmp, backup);
            }
            finally { if (File.Exists(tmp)) File.Delete(tmp); }
        }
        Payload.Verify(backup, hash);
    }

    protected virtual void RunOfficialInstaller(string dir, string before)
    {
        status("Installing the verified greycard " + Pack.Version + " runtime…");
        Directory.CreateDirectory(Store);
        string tmp = Payload.Unique(Path.GetTempPath(), "");
        Directory.CreateDirectory(tmp);
        string installer = Path.Combine(tmp, "greycard-setup.exe");
        string log = Path.Combine(Store, "official-setup.log");
        try
        {
            Payload.Extract("installer", installer, Pack.Setup);
            CheckClosed();
            if (before != null) Payload.Verify(Target, before);
            else Payload.Require(!File.Exists(Target), "greycard appeared during setup. Please retry.");
            var args = "/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS " +
                       "/NORESTARTAPPLICATIONS /DIR=\"" + dir + "\" /LOG=\"" + log + "\"";
            var info = new ProcessStartInfo(installer, args) { UseShellExecute = false, WorkingDirectory = tmp };
            using (var process = Process.Start(info))
            {
                process.WaitForExit();
                Payload.Require(process.ExitCode == 0, "Official setup returned " + process.ExitCode +
                                ". See " + log);
            }
        }
        finally
        {
            if (File.Exists(installer)) File.Delete(installer);
            if (Directory.Exists(tmp) && !Directory.EnumerateFileSystemEntries(tmp).Any()) Directory.Delete(tmp);
        }
    }

    int Finish(string result, int code)
    {
        Message = result;
        status(result);
        return code;
    }

    protected virtual bool HasHandler()
    {
        using (var association = Registry.ClassesRoot.OpenSubKey(".lp5"))
            return association != null && !String.IsNullOrEmpty(association.GetValue("") as string);
    }

    protected virtual void Import(string package)
    {
        using (Process.Start(new ProcessStartInfo(package) { UseShellExecute = true })) { }
    }

    int EnsureProfile()
    {
        var state = NativeProfile.Inspect(Profiles);
        if (state == ProfileState.Ready)
            return Finish("greycard " + Pack.Version +
                " with Loupedeck+ is ready. Your existing profile was kept. Use the usual greycard shortcut.", 0);

        // Never write to Logi's settings tree. Hand this package to the same
        // registered file association Explorer uses when opening an .lp5.
        string folder = Path.Combine(Store, "Profiles", Pack.Profile.Substring(0, 12));
        Directory.CreateDirectory(folder);
        string package = Path.Combine(folder, "greycard-Loupedeck-Plus.lp5");
        Payload.ExportProfile(package);
        if (state == ProfileState.Different)
            return Finish("greycard is ready. A different greycard profile was kept. To add this layout, open " +
                          package + " in Loupedeck.", 2);
        if (!HasHandler())
            return Finish("greycard is ready. Install the Loupedeck software and run this setup again " +
                          "to add the controller profile.", 2);
        status("Confirm the profile import in Loupedeck if prompted…");
        try
        {
            Import(package);
        }
        catch (System.ComponentModel.Win32Exception)
        {
            return Finish("greycard is ready. Loupedeck could not open the profile. Import " + package +
                          " in the Loupedeck application.", 2);
        }
        for (int i = 0; i < 60; ++i)
        {
            Thread.Sleep(500);
            if (NativeProfile.Inspect(Profiles) == ProfileState.Ready)
                return Finish("greycard and the Loupedeck+ profile are ready. Open a photo in Develop to start.", 0);
        }
        return Finish("greycard is ready. The profile import is unconfirmed. Finish the import in Loupedeck. " +
                      "The package is at " + package, 2);
    }

    public int Run(bool restore, bool verify)
    {
        status("Checking greycard and your controller profile…");
        string registered;
        string dir = Locate(out registered);
        if (registered != null) CheckVersion(registered);
        string before = null;
        if (File.Exists(Target))
        {
            string version = FileVersionInfo.GetVersionInfo(Target).FileVersion;
            before = Payload.Hash(Target);
            CheckKnown(version, before);
            Payload.Require(registered == null || version == registered,
                            "The installed file and registered version disagree. Check the installation first.");
        }
        else
        {
            Payload.Require(registered == null && (!Directory.Exists(dir) ||
                            !Directory.EnumerateFileSystemEntries(dir).Any()),
                            "The existing folder is incomplete. Repair greycard before running this setup.");
        }
        bool complete = registered == Pack.Version && MatchesRuntime(dir);
        if (verify)
        {
            Payload.Require(before == Pack.Gui && complete, "The expected Loupedeck+ build is not installed.");
            return NativeProfile.Inspect(Profiles) == ProfileState.Ready ?
                Finish("Installed GUI, runtime and controller profile verified.", 0) :
                Finish("The app is installed. The controller profile was not detected.", 2);
        }
        if (restore)
        {
            Payload.Require(registered == Pack.Version && (before == Pack.Gui || before == Pack.Official),
                            "Restore is limited to this version and this build.");
            if (before == Pack.Official && complete) return Finish("Official greycard is already installed.", 0);
        }
        else if (before == Pack.Gui && complete) return EnsureProfile();

        CheckClosed();
        if (before != null)
        {
            status("Saving a copy of the current greycard application…");
            SaveCopy(before);
        }
        if (restore || !complete)
        {
            RunOfficialInstaller(dir, before);
            Payload.Require(String.Equals(dir, Locate(out registered), StringComparison.OrdinalIgnoreCase)
                            && registered == Pack.Version && MatchesRuntime(dir),
                            "Unexpected install folder, version or runtime. See " +
                            Path.Combine(Store, "official-setup.log"));
            Payload.Verify(Target, Pack.Official);
        }
        if (restore)
            return Finish("Official greycard " + Pack.Version + " is restored. The controller profile was kept. " +
                          "Its extra dial commands require the Loupedeck+ build.", 0);
        status("Installing Loupedeck+ support…");
        string original = complete ? before : Pack.Official;
        if (original != before) SaveCopy(original);
        CheckClosed();
        Payload.Replace(Target, original);
        return EnsureProfile();
    }

    static void ExpectRejection(Action action)
    {
        try { action(); }
        catch (InvalidOperationException) { return; }
        throw new Exception("A required safety check did not reject the input.");
    }

    // Exercise the real embedded files and swap code in a private, disposable
    // directory. Never invoke the nested installer or the real profile handler.
    public static void SelfTest()
    {
        string temp = Payload.Unique(Path.GetTempPath(), "");
        Directory.CreateDirectory(temp);
        try
        {
            CheckKnown(Pack.Version, Pack.Gui);
            CheckKnown(Pack.Version, Pack.Official);
            ExpectRejection(() => CheckVersion("999.0.0"));
            ExpectRejection(() => CheckVersion("unknown"));
            ExpectRejection(() => CheckKnown(Pack.Version, new string('0', 64)));
            string target = Path.Combine(temp, "greycard-ui.exe");
            File.WriteAllText(target, "existing");
            string original = Payload.Hash(target);
            ExpectRejection(() => Payload.Replace(target, Pack.Official));
            Payload.Verify(target, original);
            Payload.Replace(target, original);
            Payload.Verify(target, Pack.Gui);
            Payload.Require(FileVersionInfo.GetVersionInfo(target).FileVersion == Pack.Version,
                            "Embedded app version mismatch");
            Payload.Extract("installer", Path.Combine(temp, "official.exe"), Pack.Setup);
            string profile = Path.Combine(temp, "test.lp5");
            Payload.ExportProfile(profile);
            Payload.ExportProfile(profile);
            string dir = Path.Combine(temp, "Profiles");
            Payload.Require(NativeProfile.Inspect(dir) == ProfileState.Missing, "False profile detection");
            string slot = Path.Combine(dir, Pack.ProfileId);
            Directory.CreateDirectory(slot);
            Payload.Require(NativeProfile.Inspect(dir) == ProfileState.Different, "Profile conflict missed");
            using (var stream = File.OpenRead(profile))
            using (var zip = new ZipArchive(stream))
            using (var file = File.Create(Path.Combine(slot, "ProfileInfo.json")))
            using (var entry = zip.GetEntry("ProfileInfo.json").Open()) entry.CopyTo(file);
            Payload.Require(NativeProfile.Inspect(dir) == ProfileState.Ready, "Missing packaged profile");
        }
        finally
        {
            string slot = Path.Combine(temp, "Profiles", Pack.ProfileId);
            if (Directory.Exists(slot))
            {
                File.Delete(Path.Combine(slot, "ProfileInfo.json"));
                Directory.Delete(slot);
            }
            if (Directory.Exists(Path.Combine(temp, "Profiles"))) Directory.Delete(Path.Combine(temp, "Profiles"));
            foreach (string name in new [] { "greycard-ui.exe", "official.exe", "test.lp5" })
                File.Delete(Path.Combine(temp, name));
            Directory.Delete(temp);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool interactive = args.Length == 0;
        try
        {
            if (args.Length == 1 && args[0] == "--self-test") { SelfTest(); return 0; }
            if (!interactive && (args.Length != 1 ||
                !new [] { "--install", "--restore", "--verify" }.Contains(args[0]))) return 64;
            bool owns;
            using (var mutex = new Mutex(true, @"Local\greycard-loupedeck-setup", out owns))
            {
                Payload.Require(owns, "Another greycard Loupedeck+ setup is already running.");
                if (interactive) return Wizard.Open();
                var setup = new Setup(Console.WriteLine);
                return setup.Run(args[0] == "--restore", args[0] == "--verify");
            }
        }
        catch (Exception ex)
        {
            if (interactive) System.Windows.Forms.MessageBox.Show(ex.Message,
                "greycard Loupedeck+ Setup", System.Windows.Forms.MessageBoxButtons.OK,
                System.Windows.Forms.MessageBoxIcon.Error);
            else Console.Error.WriteLine(ex.ToString());
            return 1;
        }
    }
}
