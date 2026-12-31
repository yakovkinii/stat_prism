#  Copyright (C) 2023-2026  StatPrism Team
#  Balashevych O. K., Petrova N. V., Yakovkin I. I.
#
#  This file is part of StatPrism.
#
#  StatPrism is free software: you can redistribute it and/or modify it under
#  the terms of the GNU General Public License as published by the Free Software
#  Foundation, either version 3 of the License, or (at your option) any later
#  version.
#
#  StatPrism is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
#  A PARTICULAR PURPOSE.  See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  StatPrism.  If not, see <https://www.gnu.org/licenses/>.


import qtawesome as qta
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QTextEdit

from src.common.decorators import log_method
from src.pyside_ext.controls import ElidedLabel, style_combo
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet


class NoScrollComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        style_combo(self)

    def wheelEvent(self, event):
        event.ignore()

    def sizeHint(self):
        # Qt's own hint leaves out a part of the styled padding, which would cut off the longest text.
        return super().sizeHint() + QtCore.QSize(8, 0)

    def paintEvent(self, event):
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        style = QtWidgets.QStyle
        room = (
            self.style()
            .subControlRect(style.ComplexControl.CC_ComboBox, option, style.SubControl.SC_ComboBoxEditField, self)
            .width()
            - 4
        )
        if self.fontMetrics().horizontalAdvance(option.currentText) > room:
            # Qt cuts a long text off without an ellipsis.
            option.currentText = self.fontMetrics().elidedText(
                option.currentText, QtCore.Qt.TextElideMode.ElideRight, room
            )
            painter = QtWidgets.QStylePainter(self)
            painter.drawComplexControl(style.ComplexControl.CC_ComboBox, option)
            painter.drawControl(style.ControlElement.CE_ComboBoxLabel, option)
            painter.end()
        else:
            super().paintEvent(event)
        # A combo box whose border is styled (see controls.style_combo) loses its native arrow.
        if "::down-arrow" in self.styleSheet():
            color = Style.Color.SecondaryText if self.isEnabled() else Style.Color.BorderElevated
            size = 16
            area = QtCore.QRect(self.width() - size - 4, (self.height() - size) // 2, size, size)
            qta.icon("mdi6.chevron-down", color=color.value).paint(QtGui.QPainter(self), area)


class QWidgetClickable(QFrame):
    clicked = QtCore.Signal()
    doubleClicked = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

    def mousePressEvent(self, event):
        self.clicked.emit()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()


class QListWidgetClickable(QtWidgets.QListWidget):
    clicked = QtCore.Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.reasonable_number_of_columns = 6
        self.height = 20
        self.placeholder = ""  # muted text shown while the list is empty

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.placeholder and self.count() == 0:
            painter = QtGui.QPainter(self.viewport())
            painter.setPen(QtGui.QColor(Style.Color.SecondaryText.value))
            painter.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)

    @log_method
    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.clicked.emit()

    def sizeHint(self):
        return QtCore.QSize(20, self.calculate_height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def calculate_height(self):
        frame = 6  # border and padding of the list, top and bottom together
        new_height = self.height * self.reasonable_number_of_columns + frame
        if self.horizontalScrollBar().isVisible():
            new_height += self.horizontalScrollBar().height()
        return new_height


class QLabelClickable(QLabel):
    clicked = QtCore.Signal()
    doubleClicked = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

    def mousePressEvent(self, event):
        self.clicked.emit()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()


class ElidedLabelClickable(ElidedLabel):
    clicked = QtCore.Signal()
    doubleClicked = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__("", parent)

    def mousePressEvent(self, event):
        self.clicked.emit()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()


class EditableLabelWordwrap(QTextEdit):
    editingFinished = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        set_stylesheet(
            self,
            css(
                border=Style.General.border,
                border_color=Style.Color.BorderElevated,
                background_color=Style.Color.BackgroundEdit,
            ),
        )
        self.textChanged.connect(self.adjustHeightToFitText)
        self.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.accept_editing = True

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.clearFocus()  # will emit editingFinished
                return True

            if event.key() == Qt.Key.Key_Escape:
                self.accept_editing = False
                self.clearFocus()
                return True
        return super().eventFilter(obj, event)

    def focusInEvent(self, event):
        self.accept_editing = True
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.editingFinished.emit(self.accept_editing)
        super().focusOutEvent(event)

    def text(self):
        return self.toPlainText()

    def adjustHeightToFitText(self):
        doc = self.document()
        doc.setTextWidth(self.width())
        self.setFixedHeight(int(doc.size().height() + 2 * self.frameWidth()))

    def scheduleAdjustHeightToFitText(self):
        QTimer.singleShot(10, self.adjustHeightToFitText)
