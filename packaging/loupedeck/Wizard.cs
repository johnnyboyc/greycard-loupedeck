// GPL-3.0-or-later
using System;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class Wizard : Form
{
    readonly Func<Action<string>, Setup> factory;
    readonly Label state;
    readonly ProgressBar progress = new ProgressBar();
    readonly Button install = new Button();
    readonly Button restore = new Button();
    readonly Button cancel = new Button();
    bool running;
    int result = 3;

    readonly int width;
    Label TextBlock(string text, int size, bool bold)
    {
        return new Label { Text = text, Font = new Font("Segoe UI", size,
            bold ? FontStyle.Bold : FontStyle.Regular), AutoSize = true,
            MaximumSize = new Size(width, 0), Margin = new Padding(0, 0, 0, 12),
            UseMnemonic = false };
    }

    static void SetButton(Button button, string text)
    {
        button.Text = text;
        button.AutoSize = true;
        button.Padding = new Padding(12, 5, 12, 5);
        button.Margin = new Padding(0, 0, 10, 0);
        button.UseVisualStyleBackColor = true;
    }

    internal Wizard(Func<Action<string>, Setup> createSetup)
    {
        factory = createSetup;
        Text = "greycard Loupedeck+ Setup";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.None;
        using (var surface = CreateGraphics())
            width = Math.Min((int)(456 * surface.DpiX / 96), Screen.PrimaryScreen.WorkingArea.Width - 96);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        StartPosition = FormStartPosition.CenterScreen;
        MaximizeBox = false;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        BackColor = Color.White;
        var panel = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown,
            AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
            WrapContents = false, Padding = new Padding(28), Margin = Padding.Empty };
        var brand = TextBlock("WINDOWS x64     /     " + Pack.Version + "     /     UNOFFICIAL BUILD", 9, true);
        brand.ForeColor = Color.FromArgb(25, 100, 95);
        panel.Controls.Add(brand);
        panel.Controls.Add(TextBlock("greycard with Loupedeck+", 19, true));
        var detail = TextBlock("Close greycard before installing. You can keep using your usual shortcut. "
            + "Your settings, library and controller profiles will stay in place.", 10, false);
        panel.Controls.Add(detail);
        panel.Controls.Add(TextBlock("Setup includes the official greycard installer and a custom editor "
            + "with dial support. It may update your file associations and user PATH. "
            + "Loupedeck may ask you to confirm a first-time profile import.", 10, false));
        progress.Size = new Size(width, 5);
        progress.Margin = new Padding(0, 6, 0, 15);
        panel.Controls.Add(progress);
        state = TextBlock("Ready to install.", 10, true);
        state.ForeColor = brand.ForeColor;
        panel.Controls.Add(state);
        var buttons = new FlowLayoutPanel { AutoSize = true, WrapContents = false,
            Margin = new Padding(0, 10, 0, 0), AutoSizeMode = AutoSizeMode.GrowAndShrink };
        SetButton(install, "Install");
        install.FlatStyle = FlatStyle.Flat;
        install.FlatAppearance.BorderSize = 0;
        install.BackColor = brand.ForeColor;
        install.ForeColor = Color.White;
        install.MinimumSize = new Size(width / 5, 0);
        SetButton(restore, "Restore official app");
        SetButton(cancel, "Cancel");
        install.Click += delegate { Start(false); };
        restore.Click += delegate {
            if (MessageBox.Show(this, "Restore official greycard " + Pack.Version +
                "? The additional dial commands will stop working. Your settings and profile will be kept.",
                "Restore official app", MessageBoxButtons.YesNo, MessageBoxIcon.Question,
                MessageBoxDefaultButton.Button2) == DialogResult.Yes) Start(true);
        };
        cancel.Click += delegate { Close(); };
        AcceptButton = install;
        CancelButton = cancel;
        buttons.Controls.AddRange(new Control[] { install, restore, cancel });
        panel.Controls.Add(buttons);
        Controls.Add(panel);
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (running && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
        };
    }

    async void Start(bool reverting)
    {
        if (running) return;
        running = true;
        install.Enabled = restore.Enabled = cancel.Enabled = false;
        progress.Style = ProgressBarStyle.Marquee;
        state.ForeColor = Color.FromArgb(25, 100, 95);
        var setup = factory(s => BeginInvoke((Action)(() => state.Text = s)));
        try
        {
            result = await Task.Run(() => setup.Run(reverting, false));
            state.Text = setup.Message;
            if (result == 2) state.ForeColor = Color.FromArgb(134, 83, 0);
            install.Visible = restore.Visible = false;
            cancel.Text = "Finish";
            AcceptButton = cancel;
        }
        catch (Exception ex)
        {
            result = 1;
            state.Text = ex.Message;
            state.ForeColor = Color.Firebrick;
            install.Enabled = restore.Enabled = true;
        }
        finally
        {
            running = false;
            progress.Style = ProgressBarStyle.Continuous;
            progress.Value = result == 1 ? 0 : 100;
            cancel.Enabled = true;
        }
    }

    public static int Open()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var window = new Wizard(report => new Setup(report)))
        {
            Application.Run(window);
            return window.result;
        }
    }
}
