import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

import '../theme.dart';
import 'common.dart';

/// (x, y) point for [FeroviaXYChart].
FlSpot spotXY(double x, double y) => FlSpot(x, y);

String fmt(double? v, [int digits = 1]) => v == null ? '–' : v.toStringAsFixed(digits);

Widget _axisLabel(BuildContext c, double v, {int? digits}) => Text(
      digits != null ? v.toStringAsFixed(digits) : (v.abs() < 10 ? v.toStringAsFixed(1) : v.toStringAsFixed(0)),
      style: TextStyle(fontSize: 10, color: c.fx.textMuted),
    );

class _Legend extends StatelessWidget {
  final List<String> names;
  final List<Color> colors;
  const _Legend(this.names, this.colors);
  @override
  Widget build(BuildContext context) => Wrap(spacing: 14, runSpacing: 4, children: [
        for (var i = 0; i < names.length; i++)
          Row(mainAxisSize: MainAxisSize.min, children: [
            Container(width: 10, height: 10, decoration: BoxDecoration(color: colors[i], shape: BoxShape.circle)),
            const SizedBox(width: 5),
            Text(names[i], style: TextStyle(fontSize: 11, color: context.fx.textSecondary)),
          ]),
      ]);
}

/// Line chart over (x, y) points, one line per series.
class FeroviaXYChart extends StatelessWidget {
  final List<List<FlSpot>> series;
  final List<String> names;
  final String tag;
  final List<Color>? colors;
  final double height;
  const FeroviaXYChart({super.key, required this.series, required this.tag, this.names = const [], this.colors, this.height = 180});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final cols = colors ?? chartPalette;
    final nonEmpty = series.any((s) => s.isNotEmpty);
    final lineColors = [for (var i = 0; i < series.length; i++) cols[i % cols.length]];
    return tagged(
      tag,
      Container(
        padding: const EdgeInsets.fromLTRB(8, 16, 16, 10),
        decoration: fx.card(),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(
            height: height,
            child: !nonEmpty
                ? Center(child: Text('No data yet', style: TextStyle(color: fx.textMuted)))
                : LineChart(
                    duration: const Duration(milliseconds: 350),
                    LineChartData(
                      gridData: FlGridData(
                        drawVerticalLine: false,
                        getDrawingHorizontalLine: (_) => FlLine(color: fx.border, strokeWidth: 0.6),
                      ),
                      borderData: FlBorderData(show: false),
                      titlesData: FlTitlesData(
                        topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        leftTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            reservedSize: 38,
                            getTitlesWidget: (v, m) => _axisLabel(context, v),
                          ),
                        ),
                      ),
                      lineTouchData: LineTouchData(
                        touchTooltipData: LineTouchTooltipData(
                          getTooltipColor: (_) => fx.surfaceAlt,
                          getTooltipItems: (spots) => [
                            for (final s in spots)
                              LineTooltipItem(s.y.toStringAsFixed(2), TextStyle(color: s.bar.color, fontWeight: FontWeight.w600)),
                          ],
                        ),
                      ),
                      lineBarsData: [
                        for (var i = 0; i < series.length; i++)
                          LineChartBarData(
                            spots: series[i],
                            isCurved: series[i].length > 2,
                            curveSmoothness: 0.2,
                            color: lineColors[i],
                            barWidth: 2.5,
                            dotData: FlDotData(show: series[i].length <= 24),
                            belowBarData: BarAreaData(show: i == 0, color: lineColors[i].withValues(alpha: 0.10)),
                          ),
                      ],
                    ),
                  ),
          ),
          if (names.isNotEmpty) ...[const SizedBox(height: 8), _Legend(names, lineColors)],
        ]),
      ),
      label: 'Line chart${names.isEmpty ? '' : ': ${names.join(', ')}'}',
      container: true,
    );
  }
}

/// Line chart where the x axis is just the position (batch 1, batch 2, ...).
class FeroviaLineChart extends StatelessWidget {
  final List<List<double>> series;
  final String tag;
  final List<String> names;
  const FeroviaLineChart({super.key, required this.series, required this.tag, this.names = const []});

  @override
  Widget build(BuildContext context) => FeroviaXYChart(
        tag: tag,
        names: names,
        series: [
          for (final s in series) [for (var j = 0; j < s.length; j++) FlSpot(j.toDouble(), s[j])],
        ],
      );
}

class FeroviaBarChart extends StatelessWidget {
  final List<String> labels;
  final List<double> values;
  final List<Color> colors;
  final String tag;
  const FeroviaBarChart({super.key, required this.labels, required this.values, required this.colors, required this.tag});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return tagged(
      tag,
      Container(
        height: 190,
        padding: const EdgeInsets.fromLTRB(8, 16, 16, 8),
        decoration: fx.card(),
        child: values.isEmpty
            ? Center(child: Text('No data yet', style: TextStyle(color: fx.textMuted)))
            : BarChart(
                duration: const Duration(milliseconds: 350),
                BarChartData(
                  borderData: FlBorderData(show: false),
                  gridData: FlGridData(
                    drawVerticalLine: false,
                    getDrawingHorizontalLine: (_) => FlLine(color: fx.border, strokeWidth: 0.6),
                  ),
                  titlesData: FlTitlesData(
                    topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                    rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                    leftTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        reservedSize: 28,
                        getTitlesWidget: (v, m) => _axisLabel(context, v, digits: 0),
                      ),
                    ),
                    bottomTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        getTitlesWidget: (v, m) => Padding(
                          padding: const EdgeInsets.only(top: 4),
                          child: Text(labels[v.toInt().clamp(0, labels.length - 1)],
                              style: TextStyle(fontSize: 10, color: fx.textMuted)),
                        ),
                      ),
                    ),
                  ),
                  barGroups: [
                    for (var i = 0; i < values.length; i++)
                      BarChartGroupData(x: i, barRods: [
                        BarChartRodData(toY: values[i], color: colors[i], width: 24, borderRadius: BorderRadius.circular(6)),
                      ]),
                  ],
                ),
              ),
      ),
      label: 'Bar chart',
      container: true,
    );
  }
}
