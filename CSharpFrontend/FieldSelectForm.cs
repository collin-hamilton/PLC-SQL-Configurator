using System;
using System.Collections.Generic;
using System.Windows.Forms;

namespace MESDashboardFrontend
{
    public partial class FieldSelectForm : Form
    {
        public List<string> SelectedFields { get; } = new();

        public FieldSelectForm(string tag, List<string> fields)
        {
            InitializeComponent();
            label1.Text = $"Select fields for {tag}";
            foreach (var f in fields)
            {
                var cb = new CheckBox { Text = f, AutoSize = true };
                flowLayoutPanel1.Controls.Add(cb);
            }
        }

        private void okButton_Click(object sender, EventArgs e)
        {
            foreach (CheckBox cb in flowLayoutPanel1.Controls)
                if (cb.Checked)
                    SelectedFields.Add(cb.Text);
            DialogResult = DialogResult.OK;
            Close();
        }
    }
}
