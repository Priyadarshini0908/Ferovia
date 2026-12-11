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
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import androidx.navigation.NavType
import androidx.navigation.navArgument
import com.ferovia.app.data.repository.FeroviaRepository
import com.ferovia.app.ui.screens.afie.AfieScreen
import com.ferovia.app.ui.screens.alerts.AlertsScreen
import com.ferovia.app.ui.screens.batches.BatchDetailScreen
import com.ferovia.app.ui.screens.batches.BatchFormScreen
import com.ferovia.app.ui.screens.batches.BatchListScreen
import com.ferovia.app.ui.screens.dashboard.DashboardScreen
import com.ferovia.app.ui.screens.twin.TwinScreen
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.launch
import javax.inject.Inject
import com.ferovia.app.ui.screens.profile.ProfileScreen
import com.ferovia.app.ui.theme.NavyBackground
import com.ferovia.app.ui.theme.NavySurface
import com.ferovia.app.ui.theme.StatusCritical
import com.ferovia.app.ui.theme.TealPrimary
import com.ferovia.app.ui.theme.TextPrimary
import com.ferovia.app.ui.theme.TextSecondary

@HiltViewModel
class AppViewModel @Inject constructor(private val repo: FeroviaRepository) : ViewModel() {
    val unread = repo.unreadCount
    fun refreshUnread() { viewModelScope.launch { repo.refreshUnread() } }
    fun clear() = repo.clearUnread()
}

@Composable
fun FeroviaNavHost(
    isLoggedIn: Boolean,
    appVm: AppViewModel = hiltViewModel(),
) {
    val unreadAlertCount by appVm.unread.collectAsStateWithLifecycle()
    LaunchedEffect(isLoggedIn) { if (isLoggedIn) appVm.refreshUnread() else appVm.clear() }
    if (isLoggedIn) com.ferovia.app.ui.components.LivePoll { appVm.refreshUnread() }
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
            enterTransition = { androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(260)) + androidx.compose.animation.slideInHorizontally(androidx.compose.animation.core.tween(260)) { it / 14 } },
            exitTransition = { androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(140)) },
            popEnterTransition = { androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(260)) },
            popExitTransition = { androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(140)) },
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
            composable(Route.Dashboard.path) { DashboardScreen() }
            composable(Route.Batches.path) {
                BatchListScreen(
                    onOpen = { navController.navigate("batches/$it") },
                    onCreate = { navController.navigate(Route.BatchNew.path) },
                )
            }
            composable(Route.BatchNew.path) {
                BatchFormScreen(
                    onBack = { navController.popBackStack() },
                    onSaved = { navController.popBackStack() },
                )
            }
            composable(
                Route.BatchDetail.path,
                arguments = listOf(navArgument("id") { type = NavType.IntType }),
            ) {
                BatchDetailScreen(
                    onBack = { navController.popBackStack() },
                    onEdit = { navController.navigate("batches/$it/edit") },
                    onDeleted = { navController.popBackStack() },
                )
            }
            composable(
                Route.BatchEdit.path,
                arguments = listOf(navArgument("id") { type = NavType.IntType }),
            ) {
                BatchFormScreen(
                    onBack = { navController.popBackStack() },
                    onSaved = { navController.popBackStack() },
                )
            }
            composable(Route.DigitalTwin.path) { TwinScreen() }
            composable(Route.Afie.path) { AfieScreen() }
            composable(Route.Alerts.path) { AlertsScreen() }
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
