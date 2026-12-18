APP_QSS = """
* {
    font-family: "Tahoma", "Segoe UI";
    font-size: 13px;
}
QMainWindow, QWidget {
    background: #090E1A;
    color: #E9EDF7;
}
QFrame#Sidebar {
    background: #0D1425;
    border-left: 1px solid #1B2740;
}
QLabel#AppTitle {
    font-size: 19px;
    font-weight: 700;
    color: #F5F7FF;
}
QLabel#Muted {
    color: #8D9AB7;
}
QLabel#SectionTitle {
    font-size: 16px;
    font-weight: 700;
    color: #F5F7FF;
}
QFrame#Card {
    background: #101A2E;
    border: 1px solid #1F2D49;
    border-radius: 14px;
}
QLabel#CardTitle {
    color: #8D9AB7;
    font-size: 12px;
}
QLabel#CardValue {
    color: #F7F9FF;
    font-size: 20px;
    font-weight: 700;
}
QLabel#Positive {
    color: #5EE6A8;
    font-weight: 700;
}
QLabel#Negative {
    color: #FF6B7A;
    font-weight: 700;
}
QPushButton {
    background: #17233A;
    border: 1px solid #263858;
    border-radius: 9px;
    padding: 9px 13px;
    color: #E8EDFA;
}
QPushButton:hover {
    background: #1D2D4B;
    border-color: #36527F;
}
QPushButton:pressed {
    background: #121C30;
}
QPushButton#Primary {
    background: #3F6EF6;
    border-color: #3F6EF6;
    color: white;
    font-weight: 700;
}
QPushButton#Primary:hover {
    background: #527FFF;
}
QComboBox {
    background: #111A2C;
    border: 1px solid #263858;
    border-radius: 9px;
    padding: 8px 12px;
    min-width: 175px;
}
QComboBox QAbstractItemView {
    background: #101A2E;
    border: 1px solid #263858;
    selection-background-color: #284B8E;
}
QTableWidget {
    background: #0E1627;
    alternate-background-color: #101B30;
    gridline-color: #1C2942;
    border: 1px solid #1C2942;
    border-radius: 10px;
}
QHeaderView::section {
    background: #131F35;
    color: #B9C3D9;
    border: none;
    border-bottom: 1px solid #263858;
    padding: 8px;
    font-weight: 700;
}
QTabWidget::pane {
    border: 1px solid #1C2942;
    border-radius: 10px;
    top: -1px;
}
QTabBar::tab {
    background: #10192A;
    color: #9DA9C2;
    padding: 10px 18px;
    border: 1px solid #1C2942;
}
QTabBar::tab:selected {
    background: #172640;
    color: #FFFFFF;
}
QProgressBar {
    background: #111A2C;
    border: 1px solid #263858;
    border-radius: 7px;
    text-align: center;
}
QProgressBar::chunk {
    background: #3F6EF6;
    border-radius: 6px;
}
QStatusBar {
    background: #0D1425;
    color: #9DA9C2;
}
QScrollBar:vertical {
    background: #0D1425;
    width: 10px;
}
QScrollBar::handle:vertical {
    background: #2A3B5D;
    border-radius: 5px;
    min-height: 25px;
}
"""
