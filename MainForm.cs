using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows.Forms;

namespace MESDashboard
{
    public class MainForm : Form
    {
        private TextBox ipTextBox;
        private ListBox availableList;
        private ListBox selectedList;
        private Button browseButton;
        private Button addButton;
        private Button removeButton;
        private Button saveButton;
        private Button runButton;
        private Button stopButton;
        private TextBox logBox;
        private Process backend;
        private const string ConfigFile = "config.json";

        public MainForm()
        {
            Text = "MES Dashboard";
            Width = 800;
            Height = 600;

            ipTextBox = new TextBox { Left = 10, Top = 10, Width = 200 };
            Controls.Add(ipTextBox);

            browseButton = new Button { Text = "Browse", Left = 220, Top = 8 };
            browseButton.Click += BrowseClick;
            Controls.Add(browseButton);

            availableList = new ListBox { Left = 10, Top = 40, Width = 250, Height = 200 };
            Controls.Add(availableList);

            addButton = new Button { Text = "->", Left = 270, Top = 90, Width = 40 };
            addButton.Click += AddClick;
            Controls.Add(addButton);

            removeButton = new Button { Text = "<-", Left = 270, Top = 140, Width = 40 };
            removeButton.Click += RemoveClick;
            Controls.Add(removeButton);

            selectedList = new ListBox { Left = 320, Top = 40, Width = 250, Height = 200 };
            Controls.Add(selectedList);

            saveButton = new Button { Text = "Save Config", Left = 580, Top = 8 };
            saveButton.Click += SaveConfig;
            Controls.Add(saveButton);

            runButton = new Button { Text = "Run", Left = 580, Top = 40 };
            runButton.Click += RunBackend;
            Controls.Add(runButton);

            stopButton = new Button { Text = "Stop", Left = 580, Top = 80, Enabled = false };
            stopButton.Click += StopBackend;
            Controls.Add(stopButton);

            logBox = new TextBox { Left = 10, Top = 250, Width = 760, Height = 300, Multiline = true, ScrollBars = ScrollBars.Vertical, ReadOnly = true };
            Controls.Add(logBox);

            LoadConfig();
        }

        private void AppendLog(string line)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action<string>(AppendLog), line);
                return;
            }
            logBox.AppendText(line + Environment.NewLine);
        }

        private void LoadConfig()
        {
            if (!File.Exists(ConfigFile)) return;
            var json = File.ReadAllText(ConfigFile);
            var cfg = JsonSerializer.Deserialize<Config>(json);
            if (cfg == null) return;
            ipTextBox.Text = cfg.plc_ip;
            selectedList.Items.Clear();
            foreach (var t in cfg.tags)
                selectedList.Items.Add(t);
        }

        private void SaveConfig(object? sender, EventArgs e)
        {
            var cfg = new Config
            {
                plc_ip = ipTextBox.Text.Trim(),
                tags = new List<string>()
            };
            foreach (var item in selectedList.Items)
                cfg.tags.Add(item.ToString()!);
            File.WriteAllText(ConfigFile, JsonSerializer.Serialize(cfg, new JsonSerializerOptions { WriteIndented = true }));
        }

        private void BrowseClick(object? sender, EventArgs e)
        {
            availableList.Items.Clear();
            var ip = ipTextBox.Text.Trim();
            if (string.IsNullOrEmpty(ip)) return;
            var proc = new Process();
            proc.StartInfo.FileName = "python";
            proc.StartInfo.Arguments = $"backend.py list-tags {ip}";
            proc.StartInfo.RedirectStandardOutput = true;
            proc.StartInfo.UseShellExecute = false;
            proc.Start();
            var output = proc.StandardOutput.ReadToEnd();
            proc.WaitForExit();
            try
            {
                var names = JsonSerializer.Deserialize<List<string>>(output);
                if (names != null)
                    foreach (var n in names)
                        if (!selectedList.Items.Contains(n))
                            availableList.Items.Add(n);
            }
            catch
            {
                MessageBox.Show("Failed to browse tags");
            }
        }

        private void AddClick(object? sender, EventArgs e)
        {
            var items = new List<object>();
            foreach (var it in availableList.SelectedItems)
                items.Add(it);
            foreach (var it in items)
            {
                availableList.Items.Remove(it);
                if (!selectedList.Items.Contains(it))
                    selectedList.Items.Add(it);
            }
        }

        private void RemoveClick(object? sender, EventArgs e)
        {
            var items = new List<object>();
            foreach (var it in selectedList.SelectedItems)
                items.Add(it);
            foreach (var it in items)
            {
                selectedList.Items.Remove(it);
                if (!availableList.Items.Contains(it))
                    availableList.Items.Add(it);
            }
        }

        private void RunBackend(object? sender, EventArgs e)
        {
            SaveConfig(sender, e);
            backend = new Process();
            backend.StartInfo.FileName = "python";
            backend.StartInfo.Arguments = "backend.py";
            backend.StartInfo.UseShellExecute = false;
            backend.StartInfo.RedirectStandardOutput = true;
            backend.StartInfo.RedirectStandardError = true;
            backend.OutputDataReceived += (s, a) => { if (a.Data != null) AppendLog(a.Data); };
            backend.ErrorDataReceived += (s, a) => { if (a.Data != null) AppendLog(a.Data); };
            backend.Start();
            backend.BeginOutputReadLine();
            backend.BeginErrorReadLine();
            runButton.Enabled = false;
            stopButton.Enabled = true;
        }

        private void StopBackend(object? sender, EventArgs e)
        {
            try
            {
                if (!backend.HasExited)
                    backend.Kill();
            }
            catch { }
            runButton.Enabled = true;
            stopButton.Enabled = false;
        }

        private class Config
        {
            public string plc_ip { get; set; } = "";
            public List<string> tags { get; set; } = new();
        }
    }
}
