import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../state/alerts_controller.dart';
import '../state/dashboard_controller.dart';
import '../state/home_tasks.dart';
import '../state/sync_controller.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import '../widgets/common.dart';
import 'batch_detail_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});
  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  late final SyncController _sync;

  Future<void> _load() {
    final auth = context.read<AuthController>();
    return context.read<DashboardController>().load(withMyBatches: RolePolicy.canCreateBatch(auth.permissions));
  }

  @override
  void initState() {
    super.initState();
    _sync = context.read<SyncController>();
    _sync.addOnChange(_onSyncChange);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  void _onSyncChange() {
    if (mounted) _load();
  }

  @override
  void dispose() {
    _sync.removeOnChange(_onSyncChange);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<DashboardController>();
    final me = context.watch<AuthController>().user;
    final perms = me?.permissionSet ?? const <String>{};
    final title = RolePolicy.title(me?.designation ?? '', me?.role ?? '');
    final fx = context.fx;
    final d = s.data;
    final org = s.selectedOrganism;
    return RefreshIndicator(
      color: fx.accent,
      backgroundColor: fx.surface,
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [
          const AppTopBar(),
          const SizedBox(height: 14),
          tagged('dashboard_title_text', Text('Home', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: fx.accent)),
              label: 'Home'),
          const SizedBox(height: 4),
          Row(children: [
            Expanded(
              child: tagged(
                'dashboard_signed_in_text',
                Text('Signed in as ${(me?.fullName.isNotEmpty ?? false) ? me!.fullName : (me?.email ?? '')} · $title',
                    style: TextStyle(color: fx.textSecondary, fontSize: 13)),
                label: 'Signed in as ${me?.fullName ?? ''} $title',
              ),
            ),
            const SizedBox(width: 8),
            RoleBadge(title, tag: 'dashboard_role_badge'),
          ]),
          ..._tasks(context, perms, s),
          if (RolePolicy.canCreateBatch(perms)) ...[
            const SectionTitle('My batches', 'dashboard_my_batches_title_text'),
            if (s.myBatches.isEmpty)
              const EmptyState(
                  icon: Icons.science_outlined,
                  message: 'You have not created any batches yet.',
                  hint: 'Batches you create will be listed here.',
                  tag: 'dashboard_my_batches_empty_text'),
            for (var i = 0; i < s.myBatches.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  tag: 'dashboard_my_batch_${i}_card',
                  label: '${s.myBatches[i].batchCode} ${s.myBatches[i].status}',
                  padding: const EdgeInsets.all(12),
                  onTap: () => openBatch(context, s.myBatches[i].id),
                  child: Row(children: [
                    Expanded(child: Text('${s.myBatches[i].batchCode} – ${s.myBatches[i].name}')),
                    StatusChip(s.myBatches[i].status, tag: 'dashboard_my_batch_${i}_status_chip'),
                  ]),
                ),
              ),
          ],
          const SizedBox(height: 10),
          if (d == null)
            s.error != null
                ? LoadState(loading: false, error: s.error, prefix: 'dashboard', onRetry: _load)
                : const Column(children: [
                    Row(children: [Expanded(child: Skeleton(height: 88, radius: 20)), SizedBox(width: 10), Expanded(child: Skeleton(height: 88, radius: 20))]),
                    SizedBox(height: 10),
                    SkeletonList(count: 3, itemHeight: 150, tag: 'dashboard_loading'),
                  ])
          else ...[
            if (s.error != null) ...[ErrorBanner(s.error!, tag: 'dashboard_error_banner'), const SizedBox(height: 10)],
            _row(
              KpiCard(label: 'Total batches', value: '${d.totalBatches}', tag: 'dashboard_total_card', accent: tealPrimary, icon: Icons.biotech),
              KpiCard(label: 'Active', value: '${d.activeBatches}', tag: 'dashboard_active_card', accent: violetAccent, icon: Icons.play_circle),
            ),
            const SizedBox(height: 10),
            _row(
              KpiCard(label: 'Completed', value: '${d.completedBatches}', tag: 'dashboard_completed_card', accent: skySecondary, icon: Icons.check_circle),
              KpiCard(
                  label: 'Titre g/L (${_short(org?.organism)})',
                  value: fmt(org?.mean('titre'), 1),
                  tag: 'dashboard_yield_card',
                  accent: amberAccent,
                  icon: Icons.trending_up),
            ),
            const SizedBox(height: 10),
            _row(
              KpiCard(label: 'Mean |ΔT| °C', value: fmt(org?.mean('mean_abs_dev_temperature'), 2), tag: 'dashboard_temp_card', accent: coralAccent, icon: Icons.thermostat),
              KpiCard(label: 'Mean |ΔpH|', value: fmt(org?.mean('mean_abs_dev_ph'), 2), tag: 'dashboard_ph_card', accent: violetAccent, icon: Icons.water_drop),
            ),
            if ((s.analytics?.organisms.length ?? 0) > 1) ...[
              const SizedBox(height: 10),
              Wrap(spacing: 8, children: [
                for (final o in s.analytics!.organisms)
                  tagged(
                    'dashboard_organism_chip_${o.organism.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), '_')}',
                    ChoiceChip(label: Text(o.organism), selected: o.organism == s.organism, onSelected: (_) => s.selectOrganism(o.organism)),
                    label: o.organism,
                  ),
              ]),
            ],
            const SectionTitle('Batch status', 'dashboard_status_title_text'),
            FeroviaBarChart(
              labels: d.statusBreakdown.keys.toList(),
              values: d.statusBreakdown.values.map((e) => e.toDouble()).toList(),
              colors: d.statusBreakdown.keys.map(statusColor).toList(),
              tag: 'dashboard_status_chart',
            ),
            const SizedBox(height: 6),
            LegendText(d.statusBreakdown.entries.map((e) => '${e.key}: ${e.value}').join('  '), tag: 'dashboard_status_legend_text'),
            const SectionTitle('Temperature (current vs target)', 'dashboard_temp_title_text'),
            FeroviaLineChart(
                names: const ['Current', 'Target'],
                series: [d.temperature.map((e) => e.current).toList(), d.temperature.map((e) => e.target).toList()],
                tag: 'dashboard_temp_chart'),
            const SectionTitle('pH (current vs target)', 'dashboard_ph_title_text'),
            FeroviaLineChart(
                names: const ['Current', 'Target'],
                series: [d.ph.map((e) => e.current).toList(), d.ph.map((e) => e.target).toList()],
                tag: 'dashboard_ph_chart'),
            const SectionTitle('Yield & biomass trend', 'dashboard_yield_title_text'),
            FeroviaLineChart(
                names: const ['Product yield', 'Biomass'],
                series: [d.yieldBiomass.map((e) => e.current).toList(), d.yieldBiomass.map((e) => e.target).toList()],
                tag: 'dashboard_yield_chart'),
          ],
        ],
      ),
    );
  }

  /// What is waiting for this user, from the real state of the batches (see buildHomeTasks).
  List<Widget> _tasks(BuildContext context, Set<String> perms, DashboardController s) {
    final unread = context.watch<AlertsController>().unread;
    final tasks = buildHomeTasks(perms, s.openBatches, unreadAlerts: unread);
    final fx = context.fx;
    return [
      const SectionTitle('Your tasks', 'home_tasks_title_text'),
      if (tasks.isEmpty)
        const EmptyState(icon: Icons.task_alt, message: 'Nothing is waiting for you.', hint: 'Tasks appear here when a batch needs your action.', tag: 'home_tasks_empty_text')
      else
        for (var i = 0; i < tasks.length && i < 12; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              tag: 'home_task_${i}_card',
              label: '${tasks[i].title}. ${tasks[i].detail}',
              padding: const EdgeInsets.all(12),
              onTap: tasks[i].batchId == null ? null : () => openBatch(context, tasks[i].batchId!),
              child: Row(children: [
                Icon(tasks[i].batchId == null ? Icons.notifications_active_outlined : Icons.assignment_outlined, color: fx.accent, size: 20),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(tasks[i].title, style: const TextStyle(fontWeight: FontWeight.w600)),
                    Text(tasks[i].detail, style: TextStyle(fontSize: 12, color: fx.textMuted)),
                  ]),
                ),
                if (tasks[i].batchId != null) Icon(Icons.chevron_right, color: fx.textMuted),
              ]),
            ),
          ),
      if (tasks.length > 12) Text('and ${tasks.length - 12} more', style: TextStyle(fontSize: 12, color: fx.textMuted)),
    ];
  }

  static String _short(String? o) {
    if (o == null || o.isEmpty) return 'organism';
    final first = o.split(' ').first;
    return first.length > 12 ? first.substring(0, 12) : first;
  }

  static Widget _row(Widget a, Widget b) => Row(children: [Expanded(child: a), const SizedBox(width: 10), Expanded(child: b)]);
}
