import 'package:flutter/material.dart';

import '../../theme.dart';
import '../../widgets/common.dart';

class SheetField {
  final String key, label;
  final String initial;
  final bool number;
  const SheetField(this.key, this.label, {this.initial = '', this.number = true});
}

/// A bottom sheet with a few fields and one Save button. [onSave] returns the server's reason when it refuses, which is shown inside the
/// sheet (the sheet stays open so nothing typed is lost); null means saved and the sheet closes. Tags: `<tag>_<key>_input`, `<tag>_save_btn`.
Future<bool> showFieldsSheet(
  BuildContext context, {
  required String tag,
  required String title,
  required List<SheetField> fields,
  required Future<String?> Function(Map<String, String> values) onSave,
  String? note,
  Widget? extra,
}) async {
  final done = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => _FieldsSheet(tag: tag, title: title, fields: fields, onSave: onSave, note: note, extra: extra),
  );
  return done == true;
}

class _FieldsSheet extends StatefulWidget {
  final String tag, title;
  final List<SheetField> fields;
  final Future<String?> Function(Map<String, String>) onSave;
  final String? note;
  final Widget? extra;
  const _FieldsSheet({required this.tag, required this.title, required this.fields, required this.onSave, this.note, this.extra});
  @override
  State<_FieldsSheet> createState() => _FieldsSheetState();
}

class _FieldsSheetState extends State<_FieldsSheet> {
  late final Map<String, TextEditingController> _c = {for (final f in widget.fields) f.key: TextEditingController(text: f.initial)};
  String? _error;
  bool _busy = false;

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final err = await widget.onSave({for (final e in _c.entries) e.key: e.value.text.trim()});
    if (!mounted) return;
    if (err == null) {
      Navigator.of(context).pop(true);
    } else {
      setState(() {
        _busy = false;
        _error = err;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 0, 16, MediaQuery.of(context).viewInsets.bottom + 16),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          tagged('${widget.tag}_title_text', Text(widget.title, style: Theme.of(context).textTheme.titleLarge)),
          if (widget.note != null) Padding(padding: const EdgeInsets.only(top: 4), child: Text(widget.note!, style: TextStyle(fontSize: 12, color: context.fx.textMuted))),
          const SizedBox(height: 12),
          if (_error != null) ...[ErrorBanner(_error!, tag: '${widget.tag}_error_banner'), const SizedBox(height: 10)],
          for (final f in widget.fields) ...[
            FeroviaTextField(
              controller: _c[f.key]!,
              label: f.label,
              tag: '${widget.tag}_${f.key}_input',
              keyboardType: f.number ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.text,
            ),
            const SizedBox(height: 10),
          ],
          if (widget.extra != null) widget.extra!,
          PrimaryButton(text: 'Save', tag: '${widget.tag}_save_btn', icon: Icons.save_outlined, loading: _busy, onPressed: _save),
        ]),
      ),
    );
  }
}

double? num0(String s) => double.tryParse(s.trim().replaceAll(',', '.'));
