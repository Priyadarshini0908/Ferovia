package com.ferovia.app.ui.navigation

import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.ferovia.app.ui.screens.auth.LoginScreen
import com.ferovia.app.ui.screens.auth.RegisterScreen
import com.ferovia.app.ui.screens.placeholder.FeaturePlaceholderScreen
import com.ferovia.app.ui.screens.profile.ProfileScreen
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.NavySurface
import com.ferovia.app.ui.theme.StatusCritical
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextPrimary
import com.ferovia.app.ui.theme.TextSecondary

@Composable
fun FeroviaNavHost(
    isLoggedIn: Boolean,
    unreadAlertCount: Int = 0,
) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route

    val showBottomBar = currentRoute in bottomNavItems.map { it.route.path }
    val startDestination = if (isLoggedIn) Route.Dashboard.path else Route.Login.path

    var wasLoggedIn by remember { mutableStateOf(isLoggedIn) }
    LaunchedEffect(isLoggedIn) {
        if (wasLoggedIn && !isLoggedIn && currentRoute != Route.Login.path && currentRoute != Route.Register.path) {
            navController.navigate(Route.Login.path) {
                popUpTo(0) { inclusive = true }
            }
        }
        wasLoggedIn = isLoggedIn
    }

    Scaffold(
        containerColor = NavyBackground,
        bottomBar = {
            if (showBottomBar) {
                NavigationBar(containerColor = NavySurface) {
                    bottomNavItems.forEach { item ->
                        val selected = currentRoute == item.route.path
                        NavigationBarItem(
                            selected = selected,
                            onClick = {
                                navController.navigate(item.route.path) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        saveState = true
                                    }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            icon = {
                                if (item.route == Route.Alerts && unreadAlertCount > 0) {
                                    BadgedBox(
                                        badge = {
                                            Badge(
                                                containerColor = StatusCritical,
                                                modifier = Modifier.testTag("nav_alerts_badge_text"),
                                            ) {
                                                Text(unreadAlertCount.toString(), color = TextPrimary)
                                            }
                                        }
                                    ) {
                                        Icon(item.icon, contentDescription = item.label)
                                    }
                                } else {
                                    Icon(item.icon, contentDescription = item.label)
                                }
                            },
                            label = { Text(item.label) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = TealPrimary,
                                selectedTextColor = TealPrimary,
                                unselectedIconColor = TextSecondary,
                                unselectedTextColor = TextSecondary,
                                indicatorColor = NavyBackground,
                            ),
                            modifier = Modifier.testTag(item.testTag),
                        )
                    }
                }
            }
        }
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = startDestination,
            modifier = Modifier.padding(innerPadding),
        ) {
            composable(Route.Login.path) {
                LoginScreen(
                    onNavigateRegister = { navController.navigate(Route.Register.path) },
                    onAuthenticated = {
                        navController.navigate(Route.Dashboard.path) {
                            popUpTo(Route.Login.path) { inclusive = true }
                        }
                    },
                )
            }
            composable(Route.Register.path) {
                RegisterScreen(
                    onNavigateLogin = { navController.popBackStack() },
                    onAuthenticated = {
                        navController.navigate(Route.Dashboard.path) {
                            popUpTo(Route.Login.path) { inclusive = true }
                        }
                    },
                )
            }
            composable(Route.Dashboard.path) {
                FeaturePlaceholderScreen(
                    title = "Dashboard",
                    subtitle = "KPIs & trend charts arriving in Phase 4",
                    tagPrefix = "dashboard",
                )
            }
            composable(Route.Batches.path) {
                FeaturePlaceholderScreen(
                    title = "Batches",
                    subtitle = "Batch CRUD, search & filters arriving in Phase 4",
                    tagPrefix = "batches",
                )
            }
            composable(Route.DigitalTwin.path) {
                FeaturePlaceholderScreen(
                    title = "Digital Twin",
                    subtitle = "Monod kinetics RK4 simulator arriving in Phase 4",
                    tagPrefix = "twin",
                )
            }
            composable(Route.Afie.path) {
                FeaturePlaceholderScreen(
                    title = "AFIE & AI",
                    subtitle = "Deviation rules & Claude recommendations arriving in Phase 4",
                    tagPrefix = "afie",
                )
            }
            composable(Route.Alerts.path) {
                FeaturePlaceholderScreen(
                    title = "Alerts",
                    subtitle = "Severity filter & notifications arriving in Phase 4",
                    tagPrefix = "alerts",
                )
            }
            composable(Route.Profile.path) {
                ProfileScreen(
                    onLoggedOut = {
                        navController.navigate(Route.Login.path) {
                            popUpTo(0) { inclusive = true }
                        }
                    },
                )
            }
        }
    }
}
