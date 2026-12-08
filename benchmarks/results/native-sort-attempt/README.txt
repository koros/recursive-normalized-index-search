This initial case was rejected by verify_source: its environment source fingerprint
contained only Python sources, while records with native_build require the shared
combined Python/native/compiler fingerprint. It is retained unmodified for audit
history and excluded from the study. No runtime algorithm failure was observed.
The harness was corrected and the whole study rerun at a new committed revision.
