from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from flask_mysqldb import MySQL
from datetime import datetime, date


app = Flask(__name__)
app.secret_key="telemedicine_secret"

# ------------------ MySQL Configuration ------------------
app.config["MYSQL_HOST"] = "localhost"
app.config["MYSQL_USER"] = "root"
app.config["MYSQL_PASSWORD"] = "Pranitha@2005"   # Your MySQL password
app.config["MYSQL_DB"] = "telemedicine"

mysql = MySQL(app)

#-----sms request----
import requests

def send_sms(name, token):

    # Example using Fast2SMS API (India friendly)
    url = "https://www.fast2sms.com/dev/bulkV2"

    payload = {
        "route": "q",
        "message": f"Hello {name}, Your token number is {token}. Please wait, your turn will come soon.",
        "language": "english",
        "numbers": "YOUR_PHONE_NUMBER"
    }

    headers = {
        "authorization": "YOUR_API_KEY",
        "Content-Type": "application/json"
    }

    try:
        requests.post(url, json=payload, headers=headers)
    except:
        print("SMS Failed (Check API)")
def send_turn_alert(name, token):
    print(f"TURN ALERT → Hello {name}, your token {token} is now being called. Please come to the consultation room.")

    # For real SMS use this instead (same API):
    """
    url = "https://www.fast2sms.com/dev/bulkV2"

    payload = {
        "route": "q",
        "message": f"Hello {name}, your token {token} is now being called. Please come.",
        "language": "english",
        "numbers": "YOUR_PHONE_NUMBER"
    }

    headers = {
        "authorization": "YOUR_API_KEY",
        "Content-Type": "application/json"
    }

    requests.post(url, json=payload, headers=headers)
    """



# ------------------ Home Page ------------------
@app.route("/")
def home():
    return render_template("index.html")


# ------------------ Register ------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])

        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO users(email, password) VALUES(%s, %s)",
            (email, password)
        )
        mysql.connection.commit()
        cur.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# ------------------ Login ------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()

        if user:
            # user[2] is password column
            if check_password_hash(user[2], password):
                session["user"] = email
                return redirect(url_for("dashboard"))
            else:
                return "Invalid Password"
        else:
            return "User Not Found"

    return render_template("login.html")


# ------------------ Dashboard ------------------
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    cur = mysql.connection.cursor()

    # Fetch latest token of logged-in patient
    today = date.today()

    cur.execute("""
        SELECT token_number, status
        FROM tokens
        WHERE patient_email=%s AND token_date=%s
        ORDER BY id DESC LIMIT 1
    """, (session["user"], today))


    token = cur.fetchone()   # this gives (token_number, status)

    cur.close()

    return render_template("dashboard.html", token=token)




# ------------------ Appointment ------------------
@app.route("/appointment", methods=["GET", "POST"])
def appointment():
    if "user" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        patient_email = request.form["patient_email"]
        doctor_name = request.form["doctor_name"]
        appointment_date = request.form["appointment_date"]
        symptoms = request.form["symptoms"]

        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO appointments
            (patient_email, doctor_name, appointment_date, symptoms)
            VALUES (%s, %s, %s, %s)
        """, (patient_email, doctor_name, appointment_date, symptoms))

        mysql.connection.commit()
        cur.close()

        return "Appointment Booked Successfully!"

    return render_template("appointment.html")


# ------------------ Doctor Dashboard ------------------
@app.route("/doctor")
def doctor():
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM appointments")
    appointments = cur.fetchall()
    cur.close()

    return render_template("doctor.html", appointments=appointments)


#-----meeting link-----
@app.route("/add_link/<int:id>", methods=["POST"])
def add_link(id):
    meeting_link = request.form["meeting_link"]

    cur = mysql.connection.cursor()
    cur.execute(
        "UPDATE appointments SET meeting_link=%s WHERE id=%s",
        (meeting_link, id)
    )
    mysql.connection.commit()
    cur.close()

    return redirect(url_for("doctor"))

#-----token-------
@app.route("/book_token", methods=["GET", "POST"])
def book_token():
    if "user" not in session:
        return redirect(url_for("login"))

    # ⏰ Check Time Limit
    now = datetime.now().time()
    start_time = datetime.strptime("10:00", "%H:%M").time()
    end_time = datetime.strptime("16:00", "%H:%M").time()

    if not (start_time <= now <= end_time):
        return render_template("token.html",
                               error="Token booking allowed only between 10 AM to 4 PM")

    if request.method == "POST":
        patient_name = request.form["patient_name"]
        patient_email = session["user"]

        cur = mysql.connection.cursor()

        today = date.today()

        cur = mysql.connection.cursor()

        # Count only today's tokens
        cur.execute("SELECT COUNT(*) FROM tokens WHERE token_date=%s", (today,))
        count = cur.fetchone()[0]

        token_number = count + 1


        cur.execute("""
            INSERT INTO tokens (patient_name, patient_email, token_number, status, token_date)
            VALUES (%s, %s, %s, %s, %s)
        """, (patient_name, patient_email, token_number, "Waiting", today))


        mysql.connection.commit()
        cur.close()

        # SMS trigger (we add below)
        send_sms(patient_name, token_number)

        return render_template("token.html", token=token_number)

    return render_template("token.html")


#---doctor update queue
@app.route("/update_token/<int:id>")
def update_token(id):
    cur = mysql.connection.cursor()
    cur.execute("UPDATE tokens SET status='Next' WHERE id=%s", (id,))
    mysql.connection.commit()
    cur.close()
    return redirect("/doctor")
#---token board---
@app.route("/token_board")
def token_board():
    from datetime import date

    today = date.today()
    cur = mysql.connection.cursor()

    # Get today's tokens
    cur.execute("""
        SELECT token_number, patient_name
        FROM tokens
        WHERE token_date=%s
        ORDER BY token_number
    """, (today,))
    tokens = cur.fetchall()

    # Get current running token
    cur.execute("SELECT running_token FROM current_token WHERE id=1")
    running = cur.fetchone()[0]

    cur.close()

    return render_template("token_board.html", tokens=tokens, running=running)


#---next token---

@app.route("/next_token")
def next_token():
    today = date.today()
    cur = mysql.connection.cursor()

    # Get current running token
    cur.execute("SELECT running_token FROM current_token WHERE id=1")
    running = cur.fetchone()[0]

    # Get max token today
    cur.execute("SELECT MAX(token_number) FROM tokens WHERE token_date=%s", (today,))
    max_token = cur.fetchone()[0]

    if max_token is None or running >= max_token:
        cur.close()
        return redirect("/token_board?done=1")

    # Move to next token
    next_token_number = running + 1

    cur.execute("UPDATE current_token SET running_token=%s WHERE id=1", (next_token_number,))

    # Get patient of next token
    cur.execute("""
        SELECT patient_name
        FROM tokens
        WHERE token_number=%s AND token_date=%s
    """, (next_token_number, today))

    patient = cur.fetchone()

    mysql.connection.commit()
    cur.close()

    # Send alert SMS to next patient
    if patient:
        send_turn_alert(patient[0], next_token_number)

    return redirect("/token_board")

#----token restart----
@app.route("/reset_tokens")
def reset_tokens():
    from datetime import date

    today = date.today()
    cur = mysql.connection.cursor()

    # Delete today's tokens
    cur.execute("DELETE FROM tokens WHERE token_date=%s", (today,))

    # Reset running token
    cur.execute("UPDATE current_token SET running_token = 1 WHERE id=1")

    mysql.connection.commit()
    cur.close()

    return redirect("/token_board")




#-------logout------
@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))


# ------------------ Run Server ------------------
if __name__ == "__main__":
    app.run(debug=True)