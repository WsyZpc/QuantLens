#include <quantlens/application.hpp>

#include <QApplication>
#include <QMainWindow>
#include <QString>

int main(int argc, char* argv[])
{
    QApplication app(argc, argv);
    app.setApplicationName(QString::fromLatin1(quantlens::application_name()));

    QMainWindow window;
    window.setWindowTitle(app.applicationName());
    window.resize(960, 600);
    window.show();

    return app.exec();
}
