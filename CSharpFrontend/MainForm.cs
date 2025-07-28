using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net.NetworkInformation;
using System.Text.Json;
using System.Windows.Forms;

namespace MESDashboardFrontend
{
    public partial class MainForm : Form
    {
        private Process? backendProcess;

        public MainForm()
        {
            InitializeComponent();
            statusTimer_Tick(this, EventArgs.Empty);
            statusTimer.Start();
        }

        private void startButton_Click(object sender, EventArgs e)
        {
            if (backendProcess == null)
            {
                backendProcess = new Process();
                var script = Path.Combine(AppContext.BaseDirectory, "backend.py");
                backendProcess.StartInfo.FileName = "python";
                backendProcess.StartInfo.Arguments = script;
                backendProcess.StartInfo.WorkingDirectory = AppContext.BaseDirectory;
                backendProcess.StartInfo.UseShellExecute = false;
                backendProcess.StartInfo.CreateNoWindow = true;
                backendProcess.StartInfo.RedirectStandardOutput = true;
                backendProcess.OutputDataReceived += (s, ev) =>
                {
                    if (ev.Data != null)
                        AppendLog(ev.Data);
                };
                backendProcess.Start();
                backendProcess.BeginOutputReadLine();
                AppendLog("Backend started");
            }
        }

        private void stopButton_Click(object sender, EventArgs e)
        {
            if (backendProcess != null && !backendProcess.HasExited)
            {
                backendProcess.Kill();
                backendProcess.WaitForExit();
                backendProcess = null;
                AppendLog("Backend stopped");
            }
        }

        private void configButton_Click(object sender, EventArgs e)
        {
            using var cfg = new ConfigForm();
            if (cfg.ShowDialog() == DialogResult.OK)
            {
                AppendLog("Configuration saved");
            }
        }

        private void AppendLog(string line)
        {
            if (InvokeRequired)
            {
                Invoke(new Action<string>(AppendLog), line);
                return;
            }
            logTextBox.AppendText(line + Environment.NewLine);
        }

        private void statusTimer_Tick(object? sender, EventArgs e)
        {
            UpdateStatus();
        }

        private void UpdateStatus()
        {
            try
            {
                if (File.Exists("config.json"))
                {
                    var cfg = JsonSerializer.Deserialize<Config>(File.ReadAllText("config.json"));
                    var ip = cfg?.PlcIp ?? string.Empty;
                    if (!string.IsNullOrEmpty(ip))
                    {
                        using var ping = new Ping();
                        var reply = ping.Send(ip, 500);
                        var status = reply.Status == IPStatus.Success ? "Connected" : "Disconnected";
                        statusLabel.Text = $"PLC IP: {ip}   Status: {status}";
                    }
                    else
                    {
                        statusLabel.Text = "PLC IP not configured";
                    }
                }
                else
                {
                    statusLabel.Text = "Configuration missing";
                }
            }
            catch
            {
                statusLabel.Text = "Status error";
            }
        }
    }
}
