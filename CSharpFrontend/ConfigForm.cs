using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Windows.Forms;

namespace MESDashboardFrontend
{
    public partial class ConfigForm : Form
    {
        private Dictionary<string, int> tagOrder = new();

        public ConfigForm()
        {
            InitializeComponent();
        }

        private void ConfigForm_Load(object sender, EventArgs e)
        {
            LoadConfig();
        }

        private void LoadConfig()
        {
            if (File.Exists("config.json"))
            {
                try
                {
                    var cfg = JsonSerializer.Deserialize<Config>(File.ReadAllText("config.json"));
                    plcIpTextBox.Text = cfg?.PlcIp ?? string.Empty;
                    if (cfg?.Tags != null)
                        foreach (var t in cfg.Tags)
                            selectedListBox.Items.Add(t);
                }
                catch { }
            }
        }

        private void SaveConfig()
        {
            var cfg = new Config
            {
                PlcIp = plcIpTextBox.Text.Trim(),
                Tags = selectedListBox.Items.Cast<string>().ToList()
            };
            File.WriteAllText("config.json", JsonSerializer.Serialize(cfg, new JsonSerializerOptions { WriteIndented = true }));
        }

        private JsonDocument RunCli(params string[] args)
        {
            var script = Path.Combine(AppContext.BaseDirectory, "tag_cli.py");
            var psi = new ProcessStartInfo("python", string.Join(' ', new[] { script }.Concat(args)))
            {
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true
            };

            using var proc = Process.Start(psi);
            string output = proc!.StandardOutput.ReadToEnd();
            string err = proc.StandardError.ReadToEnd();
            proc.WaitForExit();

            if (proc.ExitCode != 0)
            {
                var message = string.IsNullOrWhiteSpace(err) ? output : err;
                throw new Exception(message.Trim());
            }

            try
            {
                return JsonDocument.Parse(output);
            }
            catch (JsonException)
            {
                var message = string.IsNullOrWhiteSpace(output) ? err : output;
                throw new Exception(message.Trim());
            }
        }

        private void connectButton_Click(object sender, EventArgs e)
        {
            var ip = plcIpTextBox.Text.Trim();
            if (string.IsNullOrEmpty(ip))
            {
                MessageBox.Show("Please enter PLC IP");
                return;
            }

            try
            {
                var doc = RunCli("list", ip);
                availableListBox.Items.Clear();
                tagOrder.Clear();
                int i = 0;
                foreach (var elem in doc.RootElement.EnumerateArray())
                {
                    var tag = elem.GetString();
                    tagOrder[tag!] = i++;
                    if (!selectedListBox.Items.Contains(tag))
                        availableListBox.Items.Add(tag);
                }
                MessageBox.Show($"Fetched {availableListBox.Items.Count} tags");
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.Message);
            }
        }

        private void addButton_Click(object sender, EventArgs e)
        {
            var ip = plcIpTextBox.Text.Trim();
            foreach (var item in availableListBox.SelectedItems.Cast<string>().ToList())
            {
                try
                {
                    var doc = RunCli("read", ip, item);
                    if (doc.RootElement.TryGetProperty("fields", out var fieldsElem))
                    {
                        var fields = fieldsElem.EnumerateArray().Select(f => f.GetString()!).ToList();
                        using var fs = new FieldSelectForm(item, fields);
                        if (fs.ShowDialog() == DialogResult.OK)
                        {
                            foreach (var f in fs.SelectedFields)
                            {
                                var entry = $"{item}.{f}";
                                if (!selectedListBox.Items.Contains(entry))
                                    selectedListBox.Items.Add(entry);
                            }
                            continue;
                        }
                    }
                    if (!selectedListBox.Items.Contains(item))
                        selectedListBox.Items.Add(item);
                }
                catch (Exception ex)
                {
                    MessageBox.Show(ex.Message);
                }
            }
        }

        private void removeButton_Click(object sender, EventArgs e)
        {
            foreach (var item in selectedListBox.SelectedItems.Cast<string>().ToList())
            {
                selectedListBox.Items.Remove(item);
                var baseTag = item.Split('.')[0];
                if (!selectedListBox.Items.Cast<string>().Any(i => i == baseTag || i.StartsWith(baseTag + ".")) &&
                    !availableListBox.Items.Contains(baseTag))
                {
                    int pos = tagOrder.TryGetValue(baseTag, out var idx) ? idx : availableListBox.Items.Count;
                    availableListBox.Items.Insert(Math.Min(pos, availableListBox.Items.Count), baseTag);
                }
            }
        }

        private void applyButton_Click(object sender, EventArgs e)
        {
            SaveConfig();
            DialogResult = DialogResult.OK;
            Close();
        }
    }

    public class Config
    {
        public string? PlcIp { get; set; }
        public List<string>? Tags { get; set; }
    }
}
