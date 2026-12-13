package com.ferovia.app.ui.navigation

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Analytics
import androidx.compose.material.icons.filled.Biotech
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Science
import androidx.compose.ui.graphics.vector.ImageVector

sealed class Route(val path: String) {
    data object Login : Route("login")
    data object Register : Route("register")
    data object Dashboard : Route("dashboard")
    data object Batches : Route("batches")
    data object BatchNew : Route("batches/new")
    data object BatchDetail : Route("batches/{id}")
    data object BatchEdit : Route("batches/{id}/edit")
    data object DigitalTwin : Route("digital_twin")
    data object Afie : Route("afie")
    data object Alerts : Route("alerts")
    data object Profile : Route("profile")
    data object Organisms : Route("organisms")
    data object Roles : Route("roles")
}

data class BottomNavItem(
    val route: Route,
    val label: String,
    val icon: ImageVector,
    val testTag: String,
)

val bottomNavItems = listOf(
    BottomNavItem(Route.Dashboard, "Dash", Icons.Filled.Dashboard, "nav_dashboard_tab"),
    BottomNavItem(Route.Batches, "Batches", Icons.Filled.Biotech, "nav_batches_tab"),
    BottomNavItem(Route.DigitalTwin, "Simulator", Icons.Filled.Science, "nav_digital_twin_tab"),
    BottomNavItem(Route.Afie, "AFIE", Icons.Filled.Analytics, "nav_afie_tab"),
    BottomNavItem(Route.Alerts, "Alerts", Icons.Filled.Notifications, "nav_alerts_tab"),
    BottomNavItem(Route.Profile, "Profile", Icons.Filled.Person, "nav_profile_tab"),
)
