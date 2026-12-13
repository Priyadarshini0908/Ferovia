package com.ferovia.app.ui

/** The same strength rule the server enforces (backend core/passwords.py), checked before sending. */
object PasswordRules {
    const val HINT = "At least 8 characters: upper and lower case letters, a number and a symbol."

    fun problem(password: String, confirm: String): String? = when {
        password != confirm -> "Passwords do not match."
        password.length < 8 || password.none { it in 'a'..'z' } || password.none { it in 'A'..'Z' } ||
            password.none { it in '0'..'9' } || password.all { it in 'a'..'z' || it in 'A'..'Z' || it in '0'..'9' } -> HINT
        else -> null
    }
}
