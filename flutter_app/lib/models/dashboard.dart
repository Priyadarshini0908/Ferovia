double? _d(dynamic v) => v is num ? v.toDouble() : null;

class TrendPoint {
  final String batchCode;
  final double current;
  final double target;
  const TrendPoint(this.batchCode, this.current, this.target);
}

class DashboardSummary {
  final int totalBatches;
  final int activeBatches;
  final int completedBatches;
  final Map<String, int> statusBreakdown;
  final List<TrendPoint> temperature;
  final List<TrendPoint> ph;
  final List<TrendPoint> yieldBiomass; // current = product yield, target = biomass (second series)

  const DashboardSummary({
    this.totalBatches = 0,
    this.activeBatches = 0,
    this.completedBatches = 0,
    this.statusBreakdown = const {},
    this.temperature = const [],
    this.ph = const [],
    this.yieldBiomass = const [],
  });

  factory DashboardSummary.fromJson(Map<String, dynamic> j) {
    List<Map<String, dynamic>> list(String k) =>
        ((j[k] as List?) ?? const []).whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
    return DashboardSummary(
      totalBatches: (j['total_batches'] as num?)?.toInt() ?? 0,
      activeBatches: (j['active_batches'] as num?)?.toInt() ?? 0,
      completedBatches: (j['completed_batches'] as num?)?.toInt() ?? 0,
      statusBreakdown: ((j['status_breakdown'] as Map?) ?? const {})
          .map((k, v) => MapEntry(k.toString(), (v as num?)?.toInt() ?? 0)),
      temperature: list('temperature_trend')
          .map((e) => TrendPoint(e['batch_code'] as String? ?? '', _d(e['current_temperature']) ?? 0, _d(e['target_temperature']) ?? 0))
          .toList(),
      ph: list('ph_trend')
          .map((e) => TrendPoint(e['batch_code'] as String? ?? '', _d(e['current_ph']) ?? 0, _d(e['target_ph']) ?? 0))
          .toList(),
      yieldBiomass: list('yield_trend')
          .map((e) => TrendPoint(e['batch_code'] as String? ?? '', _d(e['product_yield']) ?? 0, _d(e['biomass_concentration']) ?? 0))
          .toList(),
    );
  }
}

class OrganismAnalytics {
  final String organism;
  final Map<String, double?> means;
  const OrganismAnalytics(this.organism, this.means);
  double? mean(String key) => means[key];
}

class Analytics {
  final String variable;
  final List<OrganismAnalytics> organisms;
  const Analytics(this.variable, this.organisms);

  factory Analytics.fromJson(Map<String, dynamic> j) => Analytics(
        j['variable'] as String? ?? 'product_g_l',
        ((j['organisms'] as List?) ?? const []).whereType<Map>().map((o) {
          final summary = ((o['summary'] as Map?) ?? const {});
          return OrganismAnalytics(
            o['organism'] as String? ?? '',
            summary.map((k, v) => MapEntry(k.toString(), v is Map ? _d(v['mean']) : null)),
          );
        }).toList(),
      );
}

class BatchSummary {
  final int id;
  final String batchCode;
  final String name;
  final String status;
  const BatchSummary(this.id, this.batchCode, this.name, this.status);
  factory BatchSummary.fromJson(Map<String, dynamic> j) => BatchSummary(
        (j['id'] as num?)?.toInt() ?? 0,
        j['batch_code'] as String? ?? '',
        j['name'] as String? ?? '',
        j['status'] as String? ?? 'planned',
      );
}
