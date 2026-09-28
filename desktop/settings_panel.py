"""Shared backend preferences, with no synchronous networking or credential fields."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QWidget,QVBoxLayout,QFormLayout,QLabel,QSpinBox,QDoubleSpinBox,
                            QCheckBox,QPushButton,QMessageBox,QPlainTextEdit,QLineEdit,QScrollArea,QGroupBox)

class SettingsPanel(QWidget):
    def __init__(self, client):
        super().__init__()
        self.client=client
        self.fields={}
        self.loaded=False
        outer=QVBoxLayout(self)
        scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
        body=QWidget();scroll.setWidget(body);layout=QVBoxLayout(body)
        title=QLabel('Settings · shared by all dashboards');layout.addWidget(title)
        self.message=QLabel('Administrator access required.');self.message.setWordWrap(True);layout.addWidget(self.message)
        form=QFormLayout();layout.addLayout(form)
        self.extra_layout=QVBoxLayout();layout.addLayout(self.extra_layout)
        self.extra_forms={}
        for key,label,low,high in [('max_cameras','Camera limit',1,64),('quota_gb','Recording quota (GB)',1,100000),
                                  ('retention_days','Recording retention (days)',1,3650),('session_hours','New session lifetime (hours)',1,168)]:
            field=QDoubleSpinBox() if key=='quota_gb' else QSpinBox()
            field.setRange(low,high);self.fields[key]=field;form.addRow(label,field)
        for key,label in [('default_recording','Record new cameras by default'),('default_motion','Motion alerts for new cameras'),('default_ai','AI detection for new cameras (local model required)')]:
            field=QCheckBox();self.fields[key]=field;form.addRow(label,field)
        self.save_button=QPushButton('Save settings');self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save);layout.addWidget(self.save_button)
        reload=QPushButton('Reload saved settings / discard edits');reload.clicked.connect(self.load);layout.addWidget(reload)
        hosts=QPushButton('Manage allowed hosts / IPs');hosts.clicked.connect(client.show_allowed_hosts);layout.addWidget(hosts)
        add=QPushButton('Approve a host / IP');add.clicked.connect(client.approve_host);layout.addWidget(add)
        for kind,label in [('logs','Clear application logs'),('events','Clear activity / alerts'),('recordings','Delete finalized recordings')]:
            button=QPushButton(label);button.clicked.connect(lambda checked=False,k=kind:client.clear_data(k));layout.addWidget(button)
        diagnose=QPushButton('Recording diagnostics / refresh');diagnose.clicked.connect(client.show_recording_diagnostics);layout.addWidget(diagnose)
        self.diagnostics=QPlainTextEdit();self.diagnostics.setReadOnly(True);self.diagnostics.setMinimumHeight(140);layout.addWidget(self.diagnostics)
        test=QPushButton('Run synthetic recording self-test');test.clicked.connect(client.test_recording);layout.addWidget(test)
        layout.addWidget(QLabel('Active deployment values · pending restart fields are listed above'))
        self.deployment=QPlainTextEdit();self.deployment.setReadOnly(True);layout.addWidget(self.deployment)
        layout.addStretch()

    def clear(self):
        self.loaded=False;self.save_button.setEnabled(False);self.deployment.clear()
        for field in self.fields.values():
            if isinstance(field,QCheckBox):field.setChecked(False)
            elif isinstance(field,(QLineEdit,QPlainTextEdit)):field.clear()
            else:field.setValue(field.minimum())
        self.diagnostics.clear()
        self.message.setText('Administrator access required.')

    def load(self):
        if self.client.role!='admin' or not self.client.token:return
        self.save_button.setEnabled(False)
        def done(result):
            if not result:
                self.message.setText('Could not load settings. See Live overview status; retry Reload.');return
            self.populate(result)
        self.client.request('/settings',done=done)

    def populate(self,result):
        for key,spec in result.get('schema',{}).items():
            if key in self.fields:continue
            restart=key in result.get('restart_fields',[])
            group=spec.get('section','Advanced settings')
            if group not in self.extra_forms:
                box=QGroupBox(group);form=QFormLayout(box);self.extra_layout.addWidget(box);self.extra_forms[group]=form
            kind=spec.get('type')
            if kind=='boolean':field=QCheckBox()
            elif kind in ('number','integer'):
                field=QDoubleSpinBox() if kind=='number' else QSpinBox()
                if kind=='number':field.setDecimals(3)
                field.setRange(spec.get('minimum',0),spec.get('maximum',1000000))
            elif kind=='array':field=QPlainTextEdit();field.setMaximumHeight(90)
            else:field=QLineEdit()
            field.setToolTip(spec.get('description',''))
            self.fields[key]=field
            label=QLabel(key.replace('_',' ').title()+(' [restart]' if restart else ''))
            label.setToolTip(spec.get('description',''));label.setWordWrap(True)
            self.extra_forms[group].addRow(label,field)
            if spec.get('description'):
                help=QLabel(spec['description']);help.setWordWrap(True);self.extra_forms[group].addRow(help)
        for key,field in self.fields.items():
            if isinstance(field,QCheckBox):field.setChecked(result['values'][key])
            elif isinstance(field,QPlainTextEdit):field.setPlainText('\n'.join(result['values'][key]))
            elif isinstance(field,QLineEdit):field.setText(result['values'][key])
            else:field.setValue(result['values'][key])
        self.deployment.setPlainText('\n'.join(f'{key}: {value}' for key,value in result['deployment'].items()))
        self.message.setText(result['notes']+'\nPending restart: '+(', '.join(result.get('restart_pending',[])) or 'None'));self.loaded=True;self.save_button.setEnabled(True)
        self.client.statusBar().showMessage('Settings loaded from backend',5000)

    def save(self):
        if not self.loaded:return
        answer=QMessageBox.question(self,'Apply shared settings?',
            'Apply these settings for all users? Lowering quota or retention may permanently delete old recordings on the next cleanup. Network/host changes affect future enrollments. RESTART fields can change connectivity or load trusted local executables/models after restart. Existing sessions and camera feature choices are unchanged.',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        data={}
        for key,field in self.fields.items():
            if isinstance(field,QCheckBox):value=field.isChecked()
            elif isinstance(field,QPlainTextEdit):value=[line.strip() for line in field.toPlainText().splitlines() if line.strip()]
            elif isinstance(field,QLineEdit):value=field.text()
            else:value=field.value()
            data[key]=value
        self.save_button.setEnabled(False)
        def done(result):
            self.save_button.setEnabled(True)
            if result:self.populate(result);self.message.setText('Saved. '+result['notes']+'\nPending restart: '+(', '.join(result.get('restart_pending',[])) or 'None'))
            else:self.message.setText('Save failed. Changes were not confirmed; see Live overview status.')
        self.client.request('/settings','PUT',data,done)
