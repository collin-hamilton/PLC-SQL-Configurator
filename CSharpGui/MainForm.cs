using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows.Forms;

namespace CSharpGui
{
    public partial class MainForm : Form
    {
        private Process? backendProcess;
        private readonly string configPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "config.json");

        public MainForm()
        {
            InitializeComponent();
            LoadConfig();
        }

        private void browseButton_Click(object sender, EventArgs e)
        {
            var ip = ipTextBox.Text.Trim();
            if (string.IsNullOrWhiteSpace(ip))
            {
                MessageBox.Show("Enter PLC IP", "Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            try
            {
                var psi = new ProcessStartInfo("python", $"backend.py list-tags --ip {ip}")
                {
                    RedirectStandardOutput = true,
                    UseShellExecute = false,
                };
                using var proc = Process.Start(psi)!;
                string json = proc.StandardOutput.ReadToEnd();
                proc.WaitForExit();
                var tags = JsonSerializer.Deserialize<string[]>(json);
                availableListBox.Items.Clear();
                if (tags != null)
                {
                    availableListBox.Items.AddRange(tags);
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.Message, "Browse Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void addButton_Click(object sender, EventArgs e)
        {
            foreach (var item in availableListBox.SelectedItems)
            {
                if (!selectedListBox.Items.Contains(item))
                    selectedListBox.Items.Add(item);
            }
        }

        private void removeButton_Click(object sender, EventArgs e)
        {
            while (selectedListBox.SelectedItem != null)
                selectedListBox.Items.Remove(selectedListBox.SelectedItem);
        }

        private void saveButton_Click(object sender, EventArgs e)
        {
            var cfg = new Config
            {
                plc_ip = ipTextBox.Text.Trim(),
                tags = new string[selectedListBox.Items.Count]
            };
            selectedListBox.Items.CopyTo(cfg.tags, 0);
            File.WriteAllText(configPath, JsonSerializer.Serialize(cfg));
        }

        private void startButton_Click(object sender, EventArgs e)
        {
            if (backendProcess != null && !backendProcess.HasExited) return;
            var psi = new ProcessStartInfo("python", "backend.py run")
            {
                RedirectStandardOutput = true,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            backendProcess = new Process { StartInfo = psi, EnableRaisingEvents = true };
            backendProcess.OutputDataReceived += (s, a) =>
            {
                if (a.Data != null)
                    AppendLog(a.Data);
            };
            backendProcess.Start();
            backendProcess.BeginOutputReadLine();
            startButton.Enabled = false;
            stopButton.Enabled = true;
        }

        private void stopButton_Click(object sender, EventArgs e)
        {
            if (backendProcess != null && !backendProcess.HasExited)
            {
                backendProcess.Kill();
                backendProcess.WaitForExit();
            }
            startButton.Enabled = true;
            stopButton.Enabled = false;
        }

        private void AppendLog(string message)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action<string>(AppendLog), message);
                return;
            }
            if (logTextBox.TextLength > 20000)
                logTextBox.Clear();
            logTextBox.AppendText(message + Environment.NewLine);
        }

        private void LoadConfig()
        {
            if (File.Exists(configPath))
            {
                try
                {
                    var cfg = JsonSerializer.Deserialize<Config>(File.ReadAllText(configPath));
                    if (cfg != null)
                    {
                        ipTextBox.Text = cfg.plc_ip ?? string.Empty;
                        if (cfg.tags != null)
                            selectedListBox.Items.AddRange(cfg.tags);
                    }
                }
                catch { }
            }
        }
    }

    public class Config
    {
        public string? plc_ip { get; set; }
        public string[]? tags { get; set; }
    }
}
