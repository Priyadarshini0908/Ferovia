import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../policy/role_policy.dart';
import '../state/alerts_controller.dart';
import '../state/auth_controller.dart';
import '../state/prefs_controller.dart';
import '../state/sync_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'advice_screen.dart';
import 'alerts_screen.dart';
import 'batches_screen.dart';
import 'dashboard_screen.dart';
import 'profile_screen.dart';
import 'twin_screen.dart';

class _Tab {
  final String tag, label;
  final IconData icon, activeIcon;
  final Widget Function() builder;
  const _Tab(this.tag, this.label, this.icon, this.activeIcon, this.builder);
}

/// Bottom navigation. Which tabs exist follows the signed-in user's permissions (see RolePolicy.navTags);
/// tabs for features not built yet are added in the next phases.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with SingleTickerProviderStateMixin {
  int _index = 0;
  late final SyncController _sync;
  late final AnimationController _fade = AnimationController(vsync: this, duration: const Duration(milliseconds: 220), value: 1);

  static final _all = <_Tab>[
    _Tab('nav_dashboard_tab', 'Dashboard', Icons.dashboard_outlined, Icons.dashboard, () => const DashboardScreen()),
    _Tab('nav_batches_tab', 'Batches', Icons.science_outlined, Icons.science, () => const BatchesScreen()),
    _Tab('nav_digital_twin_tab', 'Simulator', Icons.insights_outlined, Icons.insights, () => const TwinScreen()),
    _Tab('nav_afie_tab', 'AFIE', Icons.auto_awesome_outlined, Icons.auto_awesome, () => const AdviceScreen()),
    _Tab('nav_alerts_tab', 'Alerts', Icons.notifications_outlined, Icons.notifications, () => const AlertsScreen()),
    _Tab('nav_profile_tab', 'Profile', Icons.person_outline, Icons.person, () => const ProfileScreen()),
  ];

  @override
  void initState() {
    super.initState();
    _sync = context.read<SyncController>()
      ..start()
      ..addOnChange(_onSync);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final alerts = context.read<AlertsController>();
      alerts.onNewAlerts = (n) {
        if (!mounted || !context.read<PrefsController>().alertPopups) return;
        showMessage(context, n == 1 ? 'A new alert came in.' : '$n new alerts came in.', error: true);
      };
      alerts.refreshUnread();
      context.read<AuthController>().refreshProfile();
    });
  }

  /// Something changed on the server (for example on the web): refresh the badge and my permissions.
  void _onSync() {
    if (!mounted) return;
    context.read<AlertsController>().refreshUnread();
    context.read<AuthController>().refreshProfile();
  }

  @override
  void dispose() {
    _sync.removeOnChange(_onSync);
    _sync.stop();
    _fade.dispose();
    super.dispose();
  }

  void _select(int i) {
    if (i == _index) return;
    setState(() => _index = i);
    _fade.forward(from: 0.25);
  }

  @override
  Widget build(BuildContext context) {
    final perms = context.watch<AuthController>().permissions;
    final visible = RolePolicy.navTags(perms);
    final tabs = _all.where((t) => visible.contains(t.tag)).toList();
    if (_index >= tabs.length) _index = 0;
    final unread = context.watch<AlertsController>().unread;
    return Scaffold(
      body: SafeArea(
        child: FadeTransition(
          opacity: CurvedAnimation(parent: _fade, curve: Curves.easeOut),
          child: IndexedStack(index: _index, children: [for (final t in tabs) t.builder()]),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: _select,
        destinations: [
          for (final t in tabs)
            tagged(
              t.tag,
              NavigationDestination(
                icon: _icon(t, unread, false),
                selectedIcon: _icon(t, unread, true),
                label: t.label,
              ),
              label: t.tag == 'nav_alerts_tab' && unread > 0 ? '${t.label}, $unread unread' : t.label,
            ),
        ],
      ),
    );
  }

  Widget _icon(_Tab t, int unread, bool selected) {
    final icon = Icon(selected ? t.activeIcon : t.icon, color: selected ? context.fx.accent : context.fx.textSecondary);
    if (t.tag != 'nav_alerts_tab' || unread == 0) return icon;
    return Badge(
      key: const Key('nav_alerts_badge_text'),
      backgroundColor: statusCritical,
      label: Text('$unread', style: const TextStyle(color: Colors.white, fontSize: 10)),
      child: icon,
    );
  }
}
