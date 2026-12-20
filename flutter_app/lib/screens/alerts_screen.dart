import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../policy/role_policy.dart';
import '../state/alerts_controller.dart';
import '../state/auth_controller.dart';
import '../state/sync_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

class AlertsScreen extends StatefulWidget {
  const AlertsScreen({super.key});
  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  late final SyncController _sync;

  @override
  void initState() {
    super.initState();
    _sync = context.read<SyncController>()..addOnChange(_onSync);
    WidgetsBinding.instance.addPostFrameCallback((_) => context.read<AlertsController>().load());
  }

  void _onSync() {
    if (mounted) context.read<AlertsController>().load();
  }

  @override
  void dispose() {
    _sync.removeOnChange(_onSync);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<AlertsController>();
    final canAck = RolePolicy.canAcknowledge(context.watch<AuthController>().permissions);
    final fx = context.fx;
    return RefreshIndicator(
      color: fx.accent,
      backgroundColor: fx.surface,
      onRefresh: c.load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [
          const AppTopBar(),
          const SizedBox(height: 14),
          Row(children: [
            Expanded(
              child: tagged('alerts_title_text', Text('Alerts', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: fx.accent)),
                  label: 'Alerts'),
            ),
            if (c.unread > 0) PillChip('${c.unread} unread', color: statusCritical, tag: 'alerts_unread_chip'),
          ]),
          const SizedBox(height: 10),
          Wrap(spacing: 8, children: [
            for (final s in AlertsController.severities)
              tagged(
                'alerts_filter_$s',
                ChoiceChip(
                  label: Text(s[0].toUpperCase() + s.substring(1)),
                  selected: c.severity == s,
                  selectedColor: severityColor(s).withValues(alpha: 0.25),
                  side: BorderSide(color: c.severity == s ? severityColor(s) : fx.border),
                  onSelected: (_) => c.setSeverity(s),
                ),
                label: 'Filter $s',
              ),
          ]),
          const SizedBox(height: 10),
          if (c.error != null && c.items.isEmpty)
            LoadState(loading: false, error: c.error, prefix: 'alerts', onRetry: c.load)
          else if (c.loading && !c.loadedOnce)
            const SkeletonList(count: 4, itemHeight: 110, tag: 'alerts_loading')
          else if (c.items.isEmpty)
            const EmptyState(
              icon: Icons.verified_outlined,
              message: 'All clear. No alerts right now.',
              hint: 'Every batch is inside its limits.',
              tag: 'alerts_empty',
              illustration: 'alert',
            )
          else
            for (var i = 0; i < c.items.length; i++) _AlertCard(alert: c.items[i], index: i, canAck: canAck),
        ],
      ),
    );
  }
}

class _AlertCard extends StatelessWidget {
  final AlertItem alert;
  final int index;
  final bool canAck;
  const _AlertCard({required this.alert, required this.index, required this.canAck});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final a = alert;
    final color = severityColor(a.severity);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: AppCard(
        accent: a.isRead ? null : color,
        tag: 'alerts_item_${index}_card',
        label: '${a.severity} alert: ${a.title}',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Icon(a.severity == 'critical' ? Icons.error : a.severity == 'warning' ? Icons.warning_amber_rounded : Icons.info_outline,
                color: color, size: 20),
            const SizedBox(width: 8),
            Expanded(
              child: tagged('alerts_item_${index}_title_text',
                  Text(a.title, style: TextStyle(fontWeight: FontWeight.w600, color: fx.text))),
            ),
            PillChip(a.severity.toUpperCase(), color: color, tag: 'alerts_item_${index}_severity_chip', semantic: a.severity),
          ]),
          if (a.message.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(a.message, style: TextStyle(color: fx.textSecondary, fontSize: 13)),
          ],
          if (a.recommendation.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text('Suggested: ${a.recommendation}', style: TextStyle(color: fx.textMuted, fontSize: 12)),
          ],
          const SizedBox(height: 8),
          Row(children: [
            if (a.batchCode != null) Text(a.batchCode!, style: TextStyle(color: fx.accent, fontSize: 12, fontWeight: FontWeight.w600)),
            if (a.occurrences > 1) Text('  ·  seen ${a.occurrences}×', style: TextStyle(color: fx.textMuted, fontSize: 12)),
            const Spacer(),
            tagged(
              'alerts_item_${index}_state_text',
              Text(a.isRead ? 'Acknowledged' : 'New', style: TextStyle(color: a.isRead ? statusSuccess : color, fontSize: 12, fontWeight: FontWeight.w600)),
            ),
          ]),
          if (!a.isRead && canAck) ...[
            const SizedBox(height: 10),
            SecondaryButton(
              text: 'Acknowledge',
              tag: 'alerts_item_${index}_mark_read_btn',
              icon: Icons.check,
              onPressed: () async {
                final err = await context.read<AlertsController>().acknowledge(a.id);
                if (err != null && context.mounted) showMessage(context, err, error: true);
              },
            ),
          ],
        ]),
      ),
    );
  }
}
