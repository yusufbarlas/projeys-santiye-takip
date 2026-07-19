# Django'nun MySQL backend'i "mysqlclient" (MySQLdb) modülünü bekler. Bu projede
# saf-Python PyMySQL kullanıyoruz (Python 3.14'te derleme derdi yok); onu MySQLdb
# gibi tanıtıyoruz ki backend hiçbir değişiklik gerektirmeden çalışsın.
import pymysql

pymysql.install_as_MySQLdb()
