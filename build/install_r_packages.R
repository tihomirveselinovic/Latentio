# Installs the R packages Latentio needs into the bundled (portable) R.
# Copyright (C) 2026 Tihomir Veselinovic - GPL-3.0-or-later
lib <- .Library  # the library folder of the bundled R itself
pkgs <- c("lavaan", "jsonlite", "psych")
need <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
if (length(need) > 0) {
  install.packages(need, lib = lib, repos = "https://cloud.r-project.org", type = "binary")
}
for (p in pkgs) {
  if (!requireNamespace(p, quietly = TRUE)) stop("Package could not be installed: ", p)
}
cat("lavaan", as.character(packageVersion("lavaan")), "installed\n")
