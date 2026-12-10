# Interface design decisions

The product is an event-operations desk with a customer ticket counter. The distinctive visual element is the simple perforated ticket on the event catalog; operational pages stay quiet and task-focused.

Tokens: ink #172D46, canvas #F3F6FA, paper #FFFFFF, action blue #1846A3, gate teal #096E69, error #AE2539. Local Segoe UI / Frutiger / DejaVu Sans typography avoids runtime font downloads. Headings use a compact scale, data uses tabular layouts and whitespace, and colored ticket posters carry real event names.

```text
Customer: navigation → event catalog → seat map + reservation summary
          → deadline + simulated checkout → QR ticket → authorized player

Staff:    account + role navigation | page title + available actions
                                   | live database totals / record table
                                   | explicit creation/configuration forms
```

The UI/UX search identified relevant flat dashboard layout and seat-feedback guidance, but its typography/marketing-pattern results did not fit this operations product. The implementation uses the verified interaction guidance and product-specific local typography instead. Large marketing animation, decorative charts and remote photography were excluded because they do not help gate or ticket operations.

All controls have visible labels, keyboard focus, native form semantics, accessible seat names and pressed/disabled states. Error messages retain the form and explain actionable state conflicts. Narrow-screen tables scroll within their containers, navigation becomes horizontal, seat maps wrap, and motion is optional. Browser checks cover mobile, tablet and desktop widths with reduced motion.
