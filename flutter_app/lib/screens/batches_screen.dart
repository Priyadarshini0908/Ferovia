import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../state/batches_controller.dart';
import '../state/sync_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import 'batch_detail_screen.dart';
import 'batch_form_screen.dart';

class BatchesScreen extends StatefulWidget {
  const BatchesScreen({super.key});
  @override
  State<BatchesScreen> createState() => _BatchesScreenState();
}

class _BatchesScreenState extends State<BatchesScreen> {
  late final SyncController _sync;
  final _search = TextEditingController();
  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    _sync = context.read<SyncController>()..addOnChange(_onSync);
    _scroll.addListener(() {
      if (_scroll.position.pixels > _scroll.position.maxScrollExtent - 300) {
        context.read<BatchesController>().loadMore();
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final c = context.read<BatchesController>();
      c.load();
      c.loadOrganisms();
    });
  }

  void _onSync() {
    if (mounted) context.read<BatchesController>().load();
  }

  @override
  void dispose() {
    _sync.removeOnChange(_onSync);
    _search.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<BatchesController>();
    final fx = context.fx;
    return RefreshIndicator(
      color: fx.accent,
      backgroundColor: fx.surface,
      onRefresh: c.load,
      child: ListView(
        controller: _scroll,
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [
          const AppTopBar(),
          const SizedBox(height: 14),
          tagged('batches_title_text', Text('Batches', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: fx.accent)),
              label: 'Batches'),
          const SizedBox(height: 12),
          if (RolePolicy.canCreateBatch(context.watch<AuthController>().permissions)) ...[
            PrimaryButton(
              text: 'New batch',
              tag: 'batches_new_btn',
              icon: Icons.add,
              onPressed: () async {
                final created = await Navigator.of(context).push<Object>(MaterialPageRoute(builder: (_) => const BatchFormScreen()));
                if (created != null && context.mounted) context.read<BatchesController>().load();
              },
            ),
            const SizedBox(height: 12),
          ],
          FeroviaTextField(
            controller: _search,
            label: 'Search by code, name or organism',
            tag: 'batches_search_input',
            prefixIcon: Icons.search,
            textInputAction: TextInputAction.search,
            onChanged: c.setSearch,
          ),
          const SizedBox(height: 10),
          DropdownButtonFormField<String>(
            key: const Key('batches_organism_dropdown'),
            initialValue: c.organisms.contains(c.organism) ? c.organism : '',
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Organism', prefixIcon: Icon(Icons.biotech_outlined)),
            items: [
              const DropdownMenuItem(value: '', child: Text('All organisms')),
              for (final n in c.organisms) DropdownMenuItem(value: n, child: Text(n, overflow: TextOverflow.ellipsis)),
            ],
            onChanged: (v) => c.setOrganism(v ?? ''),
          ),
          const SizedBox(height: 10),
          SizedBox(
            height: 40,
            child: ListView(scrollDirection: Axis.horizontal, children: [
              for (final s in BatchesController.statuses)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: tagged(
                    'batches_filter_$s',
                    ChoiceChip(
                      label: Text(s[0].toUpperCase() + s.substring(1)),
                      selected: c.status == s,
                      selectedColor: statusColor(s).withValues(alpha: 0.25),
                      side: BorderSide(color: c.status == s ? statusColor(s) : fx.border),
                      onSelected: (_) => c.setStatus(s),
                    ),
                    label: 'Filter $s',
                  ),
                ),
            ]),
          ),
          const SizedBox(height: 8),
          if (c.error != null && c.items.isEmpty)
            LoadState(loading: false, error: c.error, prefix: 'batches', onRetry: c.load)
          else if (c.loading && !c.loadedOnce)
            const SkeletonList(count: 5, tag: 'batches_loading')
          else if (c.items.isEmpty) ...[
            if (c.filtered) Center(child: SecondaryButton(text: 'Clear all filters', tag: 'batches_empty_clear_btn', icon: Icons.filter_alt_off_outlined, onPressed: c.clearFilters)),
            EmptyState(
              icon: Icons.science_outlined,
              message: c.filtered ? 'No batches match: ${c.activeFilters}.' : 'No batches yet.',
              hint: c.filtered ? 'Try a different word or clear the filters.' : 'When a batch is created it will show up here.',
              tag: 'batches_empty',
              illustration: 'bioreactor',
            ),
          ]
          else ...[
            LegendText('${c.count} batch${c.count == 1 ? '' : 'es'}', tag: 'batches_count_text'),
            const SizedBox(height: 8),
            for (var i = 0; i < c.items.length; i++) _BatchCard(batch: c.items[i], index: i),
            if (c.loadingMore) const Padding(padding: EdgeInsets.all(12), child: Center(child: CircularProgressIndicator())),
          ],
        ],
      ),
    );
  }
}

class _BatchCard extends StatelessWidget {
  final Batch batch;
  final int index;
  const _BatchCard({required this.batch, required this.index});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final b = batch;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: AppCard(
        tag: 'batches_item_${index}_card',
        label: '${b.batchCode} ${b.name} ${b.status}',
        onTap: () => openBatch(context, b.id),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Container(
            width: 5,
            height: 62,
            decoration: BoxDecoration(color: statusColor(b.status), borderRadius: BorderRadius.circular(3)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(
                  child: tagged('batches_item_${index}_code_text',
                      Text(b.batchCode, style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16, color: fx.accent))),
                ),
                StatusChip(b.status, tag: 'batches_item_${index}_status_chip'),
              ]),
              const SizedBox(height: 2),
              Text(b.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodyLarge),
              const SizedBox(height: 4),
              Text(b.organism, style: TextStyle(fontSize: 12, color: fx.textMuted)),
              const SizedBox(height: 8),
              Wrap(spacing: 14, children: [
                // not started: the setpoints, not values nobody measured
                _mini(context, Icons.thermostat, b.notStarted ? 'target ${b.targetTemperature.toStringAsFixed(1)} °C' : '${b.currentTemperature.toStringAsFixed(1)} °C'),
                _mini(context, Icons.water_drop_outlined, b.notStarted ? 'target pH ${b.targetPh.toStringAsFixed(2)}' : 'pH ${b.currentPh.toStringAsFixed(2)}'),
                _mini(context, Icons.science_outlined, '${b.volumeLiters.toStringAsFixed(0)} L'),
              ]),
            ]),
          ),
        ]),
      ),
    );
  }

  Widget _mini(BuildContext c, IconData i, String t) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(i, size: 14, color: c.fx.textMuted),
        const SizedBox(width: 3),
        Text(t, style: TextStyle(fontSize: 12, color: c.fx.textSecondary)),
      ]);
}
