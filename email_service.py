import os
import smtplib

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv


load_dotenv()


EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")


def send_email_reminder(
    to_email,
    meeting_title,
    meeting_date,
    meeting_time,
    meet_link
):
    """
    Sends reminder email using Gmail SMTP.
    Returns True if success else False.
    """

    server = None

    try:

        # =========================
        # CREATE EMAIL
        # =========================

        msg = MIMEMultipart()

        msg["From"] = EMAIL_ADDRESS
        msg["To"] = to_email
        msg["Subject"] = f"Reminder: {meeting_title}"

        body = f"""
Hello,

This is a reminder for your upcoming meeting.

Meeting Details
-------------------------
Title : {meeting_title}
Date  : {meeting_date}
Time  : {meeting_time}

Meeting Link:
{meet_link}

Please join on time.

Regards,
AI Meeting Scheduler
"""

        msg.attach(MIMEText(body, "plain"))

        # =========================
        # CONNECT TO GMAIL SMTP
        # =========================

        server = smtplib.SMTP(
            "smtp.gmail.com",
            587,
            timeout=30
        )

        server.ehlo()

        server.starttls()

        server.ehlo()

        # =========================
        # LOGIN
        # =========================

        server.login(
            EMAIL_ADDRESS,
            EMAIL_PASSWORD
        )

        # =========================
        # SEND EMAIL
        # =========================

        server.sendmail(
            EMAIL_ADDRESS,
            to_email,
            msg.as_string()
        )

        print(f"✅ Reminder email sent to {to_email}")

        return True

    except smtplib.SMTPAuthenticationError:

        print("\n❌ Gmail Authentication Failed")
        print("Check EMAIL_ADDRESS and EMAIL_PASSWORD in .env")

        return False

    except smtplib.SMTPConnectError:

        print("\n❌ Failed to connect to Gmail SMTP server")

        return False

    except TimeoutError:

        print("\n❌ Connection timed out while sending email")

        return False

    except Exception as e:

        print(f"\n❌ Failed to send email")
        print(e)

        return False

    finally:

        try:
            if server:
                server.quit()
        except:
            pass


def send_daily_summary_email(to_email: str, summary: str) -> bool:
    """Send the daily AI summary to the scheduler email address."""
    if not to_email:
        print("⚠️ No recipient email configured for daily summary.")
        return False

    server = None

    try:
        msg = MIMEMultipart()
        msg["From"] = EMAIL_ADDRESS
        msg["To"] = to_email
        msg["Subject"] = "Daily AI Meeting Summary"

        body = f"""
Hello,

Here is your AI-generated meeting briefing for today:

{summary}

Regards,
AI Meeting Scheduler
"""
        msg.attach(MIMEText(body, "plain"))

        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=30)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.sendmail(EMAIL_ADDRESS, to_email, msg.as_string())

        print(f"✅ Daily summary email sent to {to_email}")
        return True

    except smtplib.SMTPAuthenticationError:
        print("\n❌ Gmail Authentication Failed")
        print("Check EMAIL_ADDRESS and EMAIL_PASSWORD in .env")
        return False

    except smtplib.SMTPConnectError:
        print("\n❌ Failed to connect to Gmail SMTP server")
        return False

    except TimeoutError:
        print("\n❌ Connection timed out while sending email")
        return False

    except Exception as e:
        print(f"\n❌ Failed to send daily summary email: {e}")
        return False

    finally:
        try:
            if server:
                server.quit()
        except:
            pass