# 1. Getting started

This chapter covers everything before your first real piece of work: setting up a brand-new
installation, signing in, getting back in when you forget your password, joining through an
invitation, and protecting your account with two-step sign-in.

- [1.1 First run: set up a new installation](#11-first-run-set-up-a-new-installation)
- [1.2 Sign in](#12-sign-in)
- [1.3 When sign-in fails](#13-when-sign-in-fails)
- [1.4 Forgot your password](#14-forgot-your-password)
- [1.5 Join through an invitation](#15-join-through-an-invitation)
- [1.6 Turn on two-step sign-in](#16-turn-on-two-step-sign-in)
- [1.7 Sign in with two-step sign-in](#17-sign-in-with-two-step-sign-in)
- [1.8 Security keys and fingerprints](#18-security-keys-and-fingerprints)
- [1.9 Sign out](#19-sign-out)

---

## 1.1 First run: set up a new installation

*Who: the person who installed Trioptix. You do this once.*

When nobody has an account yet, opening Trioptix in a browser shows a three-step set-up
instead of the sign-in page. (If your installer put an administrator in the configuration
file, this set-up is skipped and you go straight to [sign-in](#12-sign-in).)

### Step 1 of 3 — Create the administrator

![Step 1 of 3, Create the administrator](images/01-first-run-1-admin.png)

1. Type your **First name** and **Last name**. They are shown in the top bar and on every record
   you change.
2. Type your **Email**. This is the address you will sign in with, and where Trioptix sends
   notifications and password-reset links.
3. Choose a **Password**: at least 12 characters, not a common word and not only digits.
4. Select **Continue**.

![Step 1 filled in for Alex Morgan](images/01-first-run-1-admin-filled.png)

This account can do everything. Use it to set things up, then give day-to-day work to
accounts with narrower roles ([chapter 12](12-administration.md#users)).

### Step 2 of 3 — Create your first domain and perimeter

![Step 2 of 3, domain and perimeter filled in](images/01-first-run-2-domain-filled.png)

1. **Domain name** — the part of your organisation whose data you are about to keep, for
   example *Head Office*. You can add more domains later, and nest them.
2. **Perimeter name** — the scope you assess inside that domain, for example
   *Corporate network*. Audits, risk assessments and analyses each work on one perimeter.
3. Select **Continue**.

### Step 3 of 3 — Demo data

![Step 3 of 3, Demo data](images/01-first-run-3-demo.png)

- **Load demo data** adds example domains (*Demo – Corp IT*, *Demo – Cloud Platform*), audits,
  controls, risks, vendors and five demo users. They sit in their own *Demo* domains, so they
  never mix with your own records, and an administrator can remove them later. Choose this if
  you want to explore before you start.
- **Skip** starts with an empty installation.

Either way you land on the dashboard, and the product tour starts
([chapter 2](02-the-screen.md#the-product-tour)).

![The welcome step of the tour, on first sign-in](images/01-welcome-tour.png)

> **The demo users** are Ada Admin (`admin@demo.local`), Max Manager (`manager@demo.local`),
> Ana Analyst (`analyst@demo.local`), Theo Auditee (`auditee@demo.local`) and Rita Reader
> (`reader@demo.local`). They all share one password, which your installer set in the
> configuration file (`DEMO_PASSWORD`). Signing in as each of them is the quickest way to see
> what each role sees.

---

## 1.2 Sign in

*Who: everyone.*

![The sign-in page](images/02-login.png)

1. Open the address your administrator gave you (for example `https://grc.yourcompany.com`).
2. Type your **Email** and **Password**.
3. Select **Sign in**, or press Enter.

If your organisation uses single sign-on, the page also shows a button such as
**Continue with Microsoft** (your administrator chooses the name). Select it and sign in with
your company account instead ([chapter 12](12-administration.md#sign-in-and-single-sign-on)).

You stay signed in while you work. After an hour without any activity Trioptix signs you out
and asks you to sign in again; even when you are active, you are asked again after ten hours.

---

## 1.3 When sign-in fails

![Invalid credentials](images/02-login-wrong-password.png)

**Invalid credentials.** means the email or the password is wrong. Trioptix does not say which,
so nobody can find out whether an address has an account. Check:

- Caps Lock is off.
- You used the address your account was made with (not an alias).
- Your account has not been deactivated (ask your administrator).

**Too many attempts.** After five wrong passwords in 15 minutes from the same computer, sign-in
for that account pauses for the rest of those 15 minutes. Trioptix also pauses sign-in if it
sees many failures on one account from many places, or from one place across many accounts —
the signs of someone guessing passwords. Wait 15 minutes, then try again, or
[reset your password](#14-forgot-your-password).

---

## 1.4 Forgot your password

*Who: anyone with a password. This link only appears when your installation can send email.*

1. On the sign-in page, select **Forgot your password?**

   ![Forgot password](images/02-forgot-password.png)

2. Type your **Email** and select **Send link**.

   ![The confirmation: a link is on its way](images/02-forgot-password-sent.png)

   The page always says *If an account uses this address, a link is on its way.* — whether or
   not the address has an account.
3. Open the email from Trioptix and select the link. It works **once**, for **one hour**.
4. Choose a **New password** (at least 12 characters) and select **Save password**.

   ![Choose a new password](images/02-reset-password.png)

5. You are signed out everywhere — on every computer and phone — and you sign in again with the
   new password.

No email? Check your spam folder, and wait a minute or two. You can ask for at most five
links an hour. If your installation sends no email, the link is missing from the sign-in page:
ask an administrator to set a new password for you
([chapter 12](12-administration.md#users)).

---

## 1.5 Join through an invitation

*Who: someone an administrator invited.*

An invitation arrives as an email from Trioptix with a link (the administrator can also give
you the link directly).

1. Select the link. It works for **seven days**. The page, **Join Trioptix**, shows the group
   you are invited into and the address the invitation was sent to.
2. Type your **First name** and **Last name**.
3. Choose a **Password** (at least 12 characters).
4. Select **Create account**. Your account is created, you join the group the administrator
   chose — which decides what you can see — and you are signed in.

If the link has expired or was withdrawn, the page says so: ask the administrator for a new
link ([chapter 12](12-administration.md#invitations)).

---

## 1.6 Turn on two-step sign-in

*Who: everyone. Your administrator may require it for all accounts.*

Two-step sign-in asks for a 6-digit code from your phone after your password, so a stolen
password alone is not enough to get in.

You need an authenticator app on your phone, such as Microsoft Authenticator, Google
Authenticator, 1Password or any app that supports "TOTP" codes.

1. Open the *Account menu* (your name, top right) and select **Settings**, then
   **Sign-in security**.

   ![Sign-in security, before set-up](images/02-security-settings.png)

2. Under **Authenticator app**, select **Set up**. A QR code appears.

   ![Scan the QR code, then enter the code](images/02-totp-setup.png)

3. In your authenticator app, add an account and scan the QR code. If you cannot scan it, type
   the key shown under **Or enter this key by hand** instead.
4. Type the 6-digit **Code** your app now shows, and select **Turn on**.
5. Trioptix shows **Two-step sign-in is on** and ten **Recovery codes**.

   ![Recovery codes, shown once](images/02-recovery-codes.png)

6. Save the recovery codes now: select **Download codes** (a text file) or **Copy codes** and
   paste them into your password manager. **They are shown only this once.** Each code signs
   you in one time if you lose your phone.

To turn two-step sign-in off, select **Remove** next to *Authenticator app* (not possible when
your administrator requires it for everyone).

---

## 1.7 Sign in with two-step sign-in

![Two-step sign-in prompt](images/02-two-factor-prompt.png)

1. Sign in with your email and password as usual.
2. On **Two-step sign-in**, type the 6-digit **Code** from your app and select **Verify**.
   The code changes every 30 seconds; if it is refused, wait for the next one.

**Lost your phone?** Select **Use a recovery code** and type one of your saved codes. Each code
works once. Then set up the app again on your new phone (section 1.6) to get new codes.

**No phone and no codes?** An administrator can open your user record and select
**Reset two-step sign-in** ([chapter 12](12-administration.md#users)). You then sign in with
your password alone and set it up again.

---

## 1.8 Security keys and fingerprints

Instead of (or as well as) an authenticator app, you can use a hardware key such as a
YubiKey, or the sign-in built into your computer or phone (Windows Hello, Touch ID, a
fingerprint).

1. Go to *Account menu → Settings → Sign-in security*.
2. Under **Security keys**, type a **Key name** you will recognise, for example
   *YubiKey on my keyring* or *Work laptop fingerprint*.
3. Select **Add security key** and follow what your browser asks (touch the key, or use your
   fingerprint or PIN).

The key is listed with its name. Next time you sign in, Trioptix offers the key as your second
step. Add two keys, or a key and the app, so that losing one does not lock you out.

---

## 1.9 Sign out

Open the *Account menu* (your name, top right) and select **Log out**. Always sign out on a
shared computer. Changing or resetting your password also signs you out everywhere.

---

Next: [2. Finding your way around](02-the-screen.md)
