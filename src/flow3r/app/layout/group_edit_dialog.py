# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'GroupEditDialog.ui'
##
## Created by: Qt User Interface Compiler version 6.11.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDateTimeEdit,
    QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QKeySequenceEdit, QLabel, QLayout, QLineEdit,
    QSizePolicy, QSpacerItem, QTimeEdit, QVBoxLayout,
    QWidget)

class Ui_GroupEditDialog(object):
    def setupUi(self, GroupEditDialog):
        if not GroupEditDialog.objectName():
            GroupEditDialog.setObjectName(u"GroupEditDialog")
        GroupEditDialog.resize(400, 205)
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(GroupEditDialog.sizePolicy().hasHeightForWidth())
        GroupEditDialog.setSizePolicy(sizePolicy)
        GroupEditDialog.setMinimumSize(QSize(0, 0))
        GroupEditDialog.setMaximumSize(QSize(16777215, 16777215))
        GroupEditDialog.setModal(False)
        self.verticalLayout = QVBoxLayout(GroupEditDialog)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setSizeConstraint(QLayout.SetMinAndMaxSize)
        self.label = QLabel(GroupEditDialog)
        self.label.setObjectName(u"label")
        self.label.setTextFormat(Qt.MarkdownText)

        self.verticalLayout.addWidget(self.label)

        self.frm_recording_configuration = QFrame(GroupEditDialog)
        self.frm_recording_configuration.setObjectName(u"frm_recording_configuration")
        self.frm_recording_configuration.setFrameShape(QFrame.StyledPanel)
        self.frm_recording_configuration.setFrameShadow(QFrame.Raised)
        self.formLayout = QFormLayout(self.frm_recording_configuration)
        self.formLayout.setObjectName(u"formLayout")
        self.label_3 = QLabel(self.frm_recording_configuration)
        self.label_3.setObjectName(u"label_3")

        self.formLayout.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_3)

        self.txt_recording_name = QLineEdit(self.frm_recording_configuration)
        self.txt_recording_name.setObjectName(u"txt_recording_name")

        self.formLayout.setWidget(0, QFormLayout.ItemRole.FieldRole, self.txt_recording_name)

        self.label_2 = QLabel(self.frm_recording_configuration)
        self.label_2.setObjectName(u"label_2")

        self.formLayout.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_2)

        self.dpd_recording_mode = QComboBox(self.frm_recording_configuration)
        self.dpd_recording_mode.addItem("")
        self.dpd_recording_mode.addItem("")
        self.dpd_recording_mode.setObjectName(u"dpd_recording_mode")

        self.formLayout.setWidget(1, QFormLayout.ItemRole.FieldRole, self.dpd_recording_mode)

        self.lbl_tme_duration = QLabel(self.frm_recording_configuration)
        self.lbl_tme_duration.setObjectName(u"lbl_tme_duration")

        self.formLayout.setWidget(2, QFormLayout.ItemRole.LabelRole, self.lbl_tme_duration)

        self.tme_duration = QTimeEdit(self.frm_recording_configuration)
        self.tme_duration.setObjectName(u"tme_duration")
        self.tme_duration.setDateTime(QDateTime(QDate(2000, 12, 31), QTime(20, 10, 0)))
        self.tme_duration.setMaximumTime(QTime(23, 59, 0))
        self.tme_duration.setCurrentSection(QDateTimeEdit.HourSection)

        self.formLayout.setWidget(2, QFormLayout.ItemRole.FieldRole, self.tme_duration)

        self.key_shortcut = QKeySequenceEdit(self.frm_recording_configuration)
        self.key_shortcut.setObjectName(u"key_shortcut")

        self.formLayout.setWidget(3, QFormLayout.ItemRole.FieldRole, self.key_shortcut)

        self.label_4 = QLabel(self.frm_recording_configuration)
        self.label_4.setObjectName(u"label_4")

        self.formLayout.setWidget(3, QFormLayout.ItemRole.LabelRole, self.label_4)


        self.verticalLayout.addWidget(self.frm_recording_configuration)

        self.verticalSpacer = QSpacerItem(20, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout.addItem(self.verticalSpacer)

        self.btnbox_buttons = QDialogButtonBox(GroupEditDialog)
        self.btnbox_buttons.setObjectName(u"btnbox_buttons")
        self.btnbox_buttons.setOrientation(Qt.Horizontal)
        self.btnbox_buttons.setStandardButtons(QDialogButtonBox.Apply|QDialogButtonBox.Cancel|QDialogButtonBox.Ok)

        self.verticalLayout.addWidget(self.btnbox_buttons)


        self.retranslateUi(GroupEditDialog)
        self.btnbox_buttons.accepted.connect(GroupEditDialog.accept)
        self.btnbox_buttons.rejected.connect(GroupEditDialog.reject)

        QMetaObject.connectSlotsByName(GroupEditDialog)
    # setupUi

    def retranslateUi(self, GroupEditDialog):
        GroupEditDialog.setWindowTitle(QCoreApplication.translate("GroupEditDialog", u"Configure Group", None))
        self.label.setText(QCoreApplication.translate("GroupEditDialog", u"### Group Settings", None))
        self.label_3.setText(QCoreApplication.translate("GroupEditDialog", u"Name:", None))
        self.txt_recording_name.setText(QCoreApplication.translate("GroupEditDialog", u"Group 1", None))
        self.label_2.setText(QCoreApplication.translate("GroupEditDialog", u"Recording Mode:", None))
        self.dpd_recording_mode.setItemText(0, QCoreApplication.translate("GroupEditDialog", u"Timed", None))
        self.dpd_recording_mode.setItemText(1, QCoreApplication.translate("GroupEditDialog", u"Manual", None))

        self.lbl_tme_duration.setText(QCoreApplication.translate("GroupEditDialog", u"Duration:", None))
        self.tme_duration.setDisplayFormat(QCoreApplication.translate("GroupEditDialog", u"HH'h' mm'm' ss.zzz's'", None))
        self.label_4.setText(QCoreApplication.translate("GroupEditDialog", u"Shortcut Key:", None))
    # retranslateUi

