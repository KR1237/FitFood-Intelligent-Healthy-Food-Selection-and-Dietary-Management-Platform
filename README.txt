FITFOOD — COMPLETE FLASK PROJECT
================================

This ZIP contains the FitFood application files (app.py, requirements.txt,
start.bat, and static food images). The HTML templates are embedded in app.py.

RUN ON WINDOWS 11
-----------------
1. Extract the ZIP using Windows 'Extract All'.
2. Open the extracted FitFood_Project_Submission folder in VS Code.
3. Open Terminal and make sure the terminal is in this folder.
4. Run:
       python -m pip install -r requirements.txt
       python app.py
5. Open http://127.0.0.1:5000 in Chrome.

Or double-click start.bat after Python is installed.

ORDER FEATURES
--------------
- Place order creates a unique order number and saves the order in SQLite.
- My Orders lists the signed-in user's saved orders and ordered food lines.
- Each order has a View Bill page with subtotal, GST, delivery charge and total.
- Admin can update order status to Confirmed, Preparing, Out for Delivery,
  Delivered or Cancelled. My Orders displays the current status and progress.
- Order history and bill use the same SQLite database as checkout.
- Order retrieval also supports common older formats where the customer email
  was stored instead of a numeric user ID, and common older item JSON formats.

DATABASE — IMPORTANT FOR YOUR EXISTING ORDERS
---------------------------------------------
The app creates fitfood.db beside app.py automatically if one is not present.
To retain your old accounts and orders, copy your existing fitfood.db into this
folder BEFORE running app.py. Keep a backup of the original database. Do not
open and save it in a text editor. SQLite databases are binary files.

When the app starts, the terminal prints the exact database file path used:
    DB : ...\FitFood_Project_Submission\fitfood.db
Check this path if old orders are missing. The app cannot recreate old orders
if they were never saved in the database or if the old database is unavailable.

DEMO ACCOUNTS (if created by the app)
-------------------------------------
User:  user@fitfood.com / User@123
Admin: admin@fitfood.com / Admin@123

TECHNOLOGY
----------
Python, Flask, SQLite, HTML, CSS and JavaScript.
