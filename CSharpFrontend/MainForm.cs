using System;
using System.Diagnostics;
using System.Windows.Forms;

namespace MESDashboardFrontend
{
    public partial class MainForm : Form
    {
        private Process? backendProcess;

        public MainForm()
        {
            InitializeComponent();
        }

        private void startButton_Click(object sender, EventArgs e)
        {
            if (backendProcess == null)
            {
                backendProcess = new Process();
                backendProcess.StartInfo.FileName = "python";
                backendProcess.StartInfo.Arguments = "backend.py";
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
            // Launch the original Python configuration wizard so users can
            // browse PLC tags and update config.json. Fall back to opening the
            // file directly if Python is unavailable.
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = "python",
                    Arguments = "plc_tag_browser.py",
                    UseShellExecute = false,
                };
                using var proc = Process.Start(psi);
                proc?.WaitForExit();
            }
            catch (Exception)
            {
                // If launching the wizard fails, open the config file for
                // manual editing.
                Process.Start("notepad", "config.json");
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
    }
}
