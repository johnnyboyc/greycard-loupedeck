// Compiled as a separate test executable only. The real setup never accepts
// an alternate data directory, installer command, registry key or .lp5 path.
using System;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;

internal sealed class Fixture : Setup
{
    readonly string dir;
    string registered;
    int officialRuns, imports;
    bool closed = true, handler, badRuntime;
    Fixture(string folder, Action<string> report = null) : base(folder, report ?? Console.WriteLine)
    {
        dir = Path.Combine(folder, "Programs", "greycard");
    }

    protected override string Locate(out string version)
    {
        Target = Path.Combine(dir, "greycard-ui.exe");
        version = registered;
        return dir;
    }

    protected override void CheckClosed() { Payload.Require(closed, "Open editor"); }
    protected override bool HasHandler() { return handler; }

    protected override void Import(string package)
    {
        ++imports;
        Payload.Verify(package, Pack.Profile);
        string profileDir = Path.Combine(Profiles, Pack.ProfileId);
        Directory.CreateDirectory(profileDir);
        using (var f = File.OpenRead(package))
        using (var zip = new ZipArchive(f))
        using (var profile = zip.GetEntry("ProfileInfo.json").Open())
        using (var dest = File.Create(Path.Combine(profileDir, "ProfileInfo.json"))) profile.CopyTo(dest);
    }

    // Stand in for Inno Setup using only files from the pinned official zip.
    protected override void RunOfficialInstaller(string dest, string before)
    {
        Expect(dest == dir && (before == null || before == Payload.Hash(Target)));
        ++officialRuns;
        Directory.CreateDirectory(dir);
        foreach (string file in Directory.GetFiles("official"))
            File.Copy(file, Path.Combine(dir, Path.GetFileName(file)), true);
        registered = Pack.Version;
        if (badRuntime) File.WriteAllText(Path.Combine(dir, "greycard.exe"), "damaged");
    }

    static void Expect(bool ok) { Payload.Require(ok, "Unexpected test result"); }
    static void Reject(Action action, string message)
    {
        try { action(); }
        catch (InvalidOperationException e) { if (e.Message.Contains(message)) return; throw; }
        throw new Exception("Failed to reject " + message);
    }

    void Exercise()
    {
        if (File.Exists("previous.exe"))
        {
            registered = System.Diagnostics.FileVersionInfo.GetVersionInfo("previous.exe").FileVersion;
            string previous = Payload.Hash("previous.exe");
            Directory.CreateDirectory(dir);
            File.Copy("previous.exe", Path.Combine(dir, "greycard-ui.exe"));
            Console.WriteLine("Upgrading a copy of " + registered);
            Expect(Run(false, false) == 2 && officialRuns == 1);
            Payload.Verify(Path.Combine(Store, "Backups", previous, "greycard-ui.exe"), previous);
            Payload.Verify(Target, Pack.Gui);
        }
        else
        {
            Expect(Run(false, false) == 2 && officialRuns == 1);
            Payload.Verify(Target, Pack.Gui);
        }

        // Install with native handler, repeat, verify, restore, apply again.
        handler = true;
        Expect(Run(false, false) == 0 && imports == 1 && officialRuns == 1);
        string profile = Path.Combine(Profiles, Pack.ProfileId, "ProfileInfo.json");
        string hash = Payload.Hash(profile);
        Expect(Run(false, false) == 0 && imports == 1 && officialRuns == 1);
        Expect(Run(false, true) == 0);
        closed = false;
        Reject(() => Run(true, false), "Open editor");
        Payload.Verify(Target, Pack.Gui);
        closed = true;
        Expect(Run(true, false) == 0 && officialRuns == 2);
        Payload.Verify(Target, Pack.Official);
        Payload.Verify(Path.Combine(Store, "Backups", Pack.Gui, "greycard-ui.exe"), Pack.Gui);
        Expect(Run(false, false) == 0 && officialRuns == 2 && imports == 1);
        Payload.Verify(Path.Combine(Store, "Backups", Pack.Official, "greycard-ui.exe"), Pack.Official);
        Payload.Verify(Target, Pack.Gui);
        Payload.Verify(profile, hash);
        File.WriteAllText(profile, "{}");
        Expect(Run(false, false) == 2 && imports == 1 && File.ReadAllText(profile) == "{}");
        registered = "999.0.0";
        Reject(() => Run(false, false), "newer greycard");
        registered = Pack.Version;
        Payload.Verify(Target, Pack.Gui);
        File.AppendAllText(Target, "modified");
        Reject(() => Run(false, false), "Unrecognized greycard build");
        Expect(officialRuns == 2);
    }

    [STAThread]
    public static int Main()
    {
        try
        {
            Application.EnableVisualStyles();
            Fixture interactive = null;
            using (var wizard = new Wizard(report =>
                interactive = new Fixture("wizard", report) { handler = true }))
            {
                wizard.ShowInTaskbar = false;
                wizard.Opacity = 0;
                wizard.Show();
                wizard.PerformLayout();
                using (var bitmap = new Bitmap(wizard.Width, wizard.Height))
                {
                    wizard.DrawToBitmap(bitmap, new Rectangle(Point.Empty, wizard.Size));
                    bitmap.Save("preview.png", System.Drawing.Imaging.ImageFormat.Png);
                }
                // Run the same Install button and completion path without
                // touching the current Windows account or visible desktop.
                var button = (Button)wizard.AcceptButton;
                Expect(button.Text == "Install");
                button.PerformClick();
                var clock = System.Diagnostics.Stopwatch.StartNew();
                while (!((Button)wizard.CancelButton).Enabled && clock.Elapsed.TotalSeconds < 45)
                {
                    Application.DoEvents();
                    System.Threading.Thread.Sleep(30);
                }
                Expect(((Button)wizard.AcceptButton).Text == "Finish");
                Expect(interactive != null && interactive.officialRuns == 1 && interactive.imports == 1);
                Payload.Verify(interactive.Target, Pack.Gui);
                Console.WriteLine("Wizard Install and Finish checks passed.");
            }
            new Fixture("fixture").Exercise();
            if (File.Exists("previous.exe"))
            {
                File.Delete("previous.exe");
                new Fixture("clean").Exercise();
            }
            var broken = new Fixture("incomplete") { badRuntime = true };
            Reject(() => broken.Run(false, false), "Unexpected install folder");
            Payload.Verify(broken.Target, Pack.Official);
            Console.WriteLine("Installer fixture checks passed.");
            return 0;
        }
        catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
    }
}
