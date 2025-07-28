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
            Process.Start("notepad", "config.json");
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
