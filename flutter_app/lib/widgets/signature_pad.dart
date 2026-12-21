import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../theme.dart';
import 'common.dart';

/// A themed box to sign in with a finger (ink shows in the theme's text colour so it is visible on dark and light).
/// [SignaturePadState.toPng] returns a transparent PNG with dark ink, whatever the theme, so it reads on the white PDF page.
class SignaturePad extends StatefulWidget {
  final ValueChanged<bool>? onChanged; // true when there is something drawn
  const SignaturePad({super.key, this.onChanged});
  @override
  State<SignaturePad> createState() => SignaturePadState();
}

class SignaturePadState extends State<SignaturePad> {
  final List<List<Offset>> _strokes = [];
  Size _size = const Size(300, 150);
  static const ink = Color(0xFF0B1330);

  bool get isEmpty => _strokes.isEmpty;

  void clear() {
    setState(_strokes.clear);
    widget.onChanged?.call(false);
  }

  /// PNG of the drawing, scaled to 2x the box size, or null if nothing was drawn.
  Future<Uint8List?> toPng() async {
    if (_strokes.isEmpty) return null;
    const scale = 2.0;
    final rec = ui.PictureRecorder();
    final canvas = Canvas(rec);
    canvas.scale(scale);
    _paintStrokes(canvas, _strokes, ink);
    final img = await rec.endRecording().toImage((_size.width * scale).round(), (_size.height * scale).round());
    final data = await img.toByteData(format: ui.ImageByteFormat.png);
    return data?.buffer.asUint8List();
  }

  static void _paintStrokes(Canvas canvas, List<List<Offset>> strokes, Color color) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = 2.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke;
    for (final s in strokes) {
      if (s.length == 1) {
        canvas.drawCircle(s.first, 1.3, paint..style = PaintingStyle.fill);
        paint.style = PaintingStyle.stroke;
        continue;
      }
      final path = Path()..moveTo(s.first.dx, s.first.dy);
      for (final p in s.skip(1)) {
        path.lineTo(p.dx, p.dy);
      }
      canvas.drawPath(path, paint);
    }
  }

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return tagged(
      'signature_pad',
      Container(
        height: 150,
        decoration: BoxDecoration(
          color: fx.surfaceAlt,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: fx.accent.withValues(alpha: 0.7), width: 1.5),
        ),
        child: LayoutBuilder(builder: (context, c) {
          _size = Size(c.maxWidth, c.maxHeight);
          return ClipRRect(
            borderRadius: BorderRadius.circular(16),
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onPanStart: (d) {
                setState(() => _strokes.add([d.localPosition]));
                widget.onChanged?.call(true);
              },
              onPanUpdate: (d) => setState(() => _strokes.last.add(d.localPosition)),
              child: Stack(children: [
                if (_strokes.isEmpty)
                  Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Icon(Icons.draw_outlined, color: fx.textMuted, size: 26),
                      const SizedBox(height: 4),
                      Text('Draw your signature here', style: TextStyle(color: fx.textMuted, fontSize: 13)),
                    ]),
                  ),
                Positioned(left: 16, right: 16, bottom: 28, child: Container(height: 1, color: fx.border)),
                CustomPaint(size: Size.infinite, painter: _PadPainter(_strokes, fx.text)),
              ]),
            ),
          );
        }),
      ),
      label: 'Signature pad. Draw your signature with a finger.',
      container: true,
    );
  }
}

class _PadPainter extends CustomPainter {
  final List<List<Offset>> strokes;
  final Color ink;
  _PadPainter(this.strokes, this.ink);
  @override
  void paint(Canvas canvas, Size size) => SignaturePadState._paintStrokes(canvas, strokes, ink);
  @override
  bool shouldRepaint(covariant _PadPainter old) => true;
}
