package com.ferovia.app.ui.navigation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.unit.dp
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
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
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
import kotlinx.coroutines.flow.stateIn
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
class AppViewModel @Inject constructor(
    private val repo: FeroviaRepository,
    tokens: com.ferovia.app.data.local.TokenDataStore,
    private val auth: com.ferovia.app.data.repository.AuthRepository,
) : ViewModel() {
    /** Refetch my permissions so buttons follow what an Admin changes. */
    fun refreshMe() { viewModelScope.launch { auth.fetchProfile() } }
    val unread = repo.unreadCount
    val session: kotlinx.coroutines.flow.StateFlow<com.ferovia.app.data.local.UserSession> = tokens.sessionFlow.stateIn(
        viewModelScope, kotlinx.coroutines.flow.SharingStarted.Eagerly, com.ferovia.app.data.local.UserSession(),
    )
    fun refreshUnread() { viewModelScope.launch { repo.refreshUnread() } }
    fun clear() = repo.clearUnread()
}

@Composable
fun FeroviaNavHost(
    isLoggedIn: Boolean,
    appVm: AppViewModel = hiltViewModel(),
) {
    val unreadAlertCount by appVm.unread.collectAsStateWithLifecycle()
    val session by appVm.session.collectAsStateWithLifecycle()
    val visibleTags = com.ferovia.app.ui.RolePolicy.navTags(session.permissions)
    LaunchedEffect(isLoggedIn) { if (isLoggedIn) { appVm.refreshUnread(); appVm.refreshMe() } else appVm.clear() }
    if (isLoggedIn) com.ferovia.app.ui.components.LivePoll { appVm.refreshUnread(); appVm.refreshMe() }
    // a temporary password must be replaced before any other screen exists (the server refuses everything else too)
    if (isLoggedIn && session.mustChangePassword) {
        com.ferovia.app.ui.screens.auth.SetPasswordScreen()
        return
    }
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route

    val showBottomBar = currentRoute in bottomNavItems.map { it.route.path }
    val startDestination = if (isLoggedIn) Route.Dashboard.path else Route.Login.path

    var wasLoggedIn by remember { mutableStateOf(isLoggedIn) }
    LaunchedEffect(isLoggedIn) {
        if (wasLoggedIn && !isLoggedIn && currentRoute != Route.Login.path) {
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
                    bottomNavItems.filter { it.testTag in visibleTags }.forEach { item ->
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
                            modifier = Modifier.testTag(item.testTag).semantics {
                                if (item.route == Route.Alerts && unreadAlertCount > 0) contentDescription = "${item.label}, $unreadAlertCount unread"
                            },
                        )
                    }
                }
            }
        }
    ) { innerPadding ->
        androidx.compose.foundation.layout.Column(Modifier.padding(innerPadding)) {
        if (isLoggedIn && showBottomBar && session.permissions.isNotEmpty() && com.ferovia.app.ui.RolePolicy.isViewOnly(session.permissions)) {
            Text(
                "View-only access: you can view data but not change anything. An Admin assigns your designation.",
                color = com.ferovia.app.ui.theme.SkySecondary, style = androidx.compose.material3.MaterialTheme.typography.bodySmall,
                modifier = Modifier.fillMaxWidth().background(NavySurface).padding(horizontal = 16.dp, vertical = 6.dp).testTag("readonly_banner_text"),
            )
        }
        NavHost(
            navController = navController,
            startDestination = startDestination,
            modifier = Modifier.weight(1f),
            enterTransition = { androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(260)) + androidx.compose.animation.slideInHorizontally(androidx.compose.animation.core.tween(260)) { it / 14 } },
            exitTransition = { androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(140)) },
            popEnterTransition = { androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(260)) },
            popExitTransition = { androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(140)) },
        ) {
            composable(Route.Login.path) {
                LoginScreen(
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
                    onCreate = { navController.navigate(Route.BatchNew.path) },   // button shown with batch.create only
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
            composable(Route.DigitalTwin.path) {
                if (session.permissions.isEmpty() || com.ferovia.app.ui.RolePolicy.canSimulate(session.permissions)) TwinScreen()
                else LaunchedEffect(Unit) { navController.navigate(Route.Dashboard.path) { popUpTo(Route.Dashboard.path) { inclusive = true } } }
            }
            composable(Route.Afie.path) {
                if (com.ferovia.app.ui.RolePolicy.canUseAfieAndAi(session.permissions)) AfieScreen()
                else LaunchedEffect(Unit) { navController.navigate(Route.Dashboard.path) { popUpTo(Route.Dashboard.path) { inclusive = true } } }
            }
            composable(Route.Organisms.path) {
                if (com.ferovia.app.ui.RolePolicy.canEditOrganisms(session.permissions)) com.ferovia.app.ui.screens.organisms.OrganismsScreen(editAll = com.ferovia.app.ui.RolePolicy.canEditAllOrganismFields(session.permissions), onBack = { navController.popBackStack() })
                else LaunchedEffect(Unit) { navController.popBackStack() }
            }
            composable(Route.Roles.path) {
                if (com.ferovia.app.ui.RolePolicy.canManageUsers(session.permissions)) com.ferovia.app.ui.screens.profile.RolesScreen(onBack = { navController.popBackStack() })
                else LaunchedEffect(Unit) { navController.popBackStack() }
            }
            composable(Route.Alerts.path) { AlertsScreen() }
            composable(Route.Settings.path) {
                com.ferovia.app.ui.screens.profile.SettingsScreen(
                    onBack = { navController.popBackStack() },
                    onEditOrganisms = { navController.navigate(Route.Organisms.path) },
                    onRoles = { navController.navigate(Route.Roles.path) },
                )
            }

            composable(Route.Profile.path) {
                ProfileScreen(
                    onSettings = { navController.navigate(Route.Settings.path) },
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
}
