# Latentio computation engine: runs lavaan and returns results as JSON.
# Copyright (C) 2026 Tihomir Veselinovic - GPL-3.0-or-later
#
# Usage: Rscript engine.R job.json result.json

args <- commandArgs(trailingOnly = TRUE)
suppressPackageStartupMessages({
  library(lavaan)
  library(jsonlite)
})

job <- fromJSON(args[1], simplifyVector = TRUE)
out <- list(warnings = character(0), error = NULL,
            lavaan_version = as.character(packageVersion("lavaan")),
            r_version = paste(R.version$major, R.version$minor, sep = "."))

add_warning <- function(w) {
  out$warnings <<- unique(c(out$warnings, conditionMessage(w)))
  invokeRestart("muffleWarning")
}

df_rows <- function(x) {
  x <- as.data.frame(x, stringsAsFactors = FALSE)
  rownames(x) <- NULL
  x
}

mat_list <- function(m) {
  if (is.null(m)) return(NULL)
  m <- unclass(m)
  list(names = if (is.null(colnames(m))) names(m) else colnames(m),
       values = if (is.matrix(m)) unname(m) else unname(as.numeric(m)))
}

# ---------------------------------------------------------------- bootstrap
# Order-statistic interpolation on the normal scale (Davison & Hinkley, 1997),
# the same method that lavaan and the R package boot use for bootstrap intervals.
norm_inter <- function(t, alpha) {
  t <- sort(t[is.finite(t)])
  R <- length(t)
  vapply(alpha, function(a) {
    rk <- (R + 1) * a
    k <- trunc(rk)
    if (k <= 0) return(t[1])
    if (k >= R) return(t[R])
    if (k == rk) return(t[k])
    z <- stats::qnorm(a)
    z1 <- stats::qnorm(k / (R + 1))
    z2 <- stats::qnorm((k + 1) / (R + 1))
    t[k] + (z - z1) / (z2 - z1) * (t[k + 1] - t[k])
  }, numeric(1))
}

boot_summary <- function(draws, est0) {
  # draws: B x K matrix; est0: original estimates
  probs <- c(0.005, 0.025, 0.05, 0.95, 0.975, 0.995)
  K <- ncol(draws)
  se <- pct <- bc <- vector("list", K)
  for (k in seq_len(K)) {
    b <- draws[, k]
    b <- b[is.finite(b)]
    if (length(b) < 2 || !is.finite(est0[k])) {
      se[[k]] <- NA; pct[[k]] <- rep(NA, 6); bc[[k]] <- rep(NA, 6); next
    }
    se[[k]] <- stats::sd(b)
    if (se[[k]] < 1e-12) { pct[[k]] <- bc[[k]] <- rep(est0[k], 6); next }
    pct[[k]] <- norm_inter(b, probs)
    z0 <- stats::qnorm(sum(b < est0[k]) / length(b))
    if (!is.finite(z0)) z0 <- sign(z0) * stats::qnorm(1 - 1 / (2 * length(b)))
    bc[[k]] <- norm_inter(b, stats::pnorm(2 * z0 + stats::qnorm(probs)))
  }
  list(se = unlist(se), pct = do.call(rbind, pct), bc = do.call(rbind, bc))
}

run_bootstrap <- function(fit, job, out) {
  B <- as.integer(job$bootstrap)
  ncores <- max(1L, as.integer(job$cores))
  types <- character(0)
  if (isTRUE(job$standardized)) {
    types <- c("std.all", "std.lv")
    if (length(lavNames(fit, "ov.x")) > 0) types <- c(types, "std.nox")
  }
  FUN <- function(x) {
    est <- lavaan::parTable(x)$est
    std <- unlist(lapply(types, function(tp)
      lavaan::standardizedSolution(x, type = tp, se = FALSE, zstat = FALSE, pvalue = FALSE, ci = FALSE)$est.std))
    if (is.null(std)) std <- numeric(0)
    c(est, std)
  }
  est0 <- FUN(fit)
  n_pt <- nrow(parTable(fit))
  cl <- NULL
  if (ncores > 1) {
    cl <- parallel::makePSOCKcluster(ncores)
    on.exit(parallel::stopCluster(cl), add = TRUE)
    parallel::clusterExport(cl, "types", envir = environment())
    parallel::clusterEvalQ(cl, suppressPackageStartupMessages(library(lavaan)))
  }
  set.seed(job$bseed)
  chunk <- max(50L, ncores * 25L)
  done <- 0L
  parts <- list()
  writeLines(paste(0, B), job$progress)
  while (done < B) {
    r <- min(chunk, B - done)
    bt <- suppressWarnings(bootstrapLavaan(fit, R = r, FUN = FUN,
                                           parallel = if (ncores > 1) "snow" else "no",
                                           ncpus = ncores, cl = cl, iseed = job$bseed + done))
    parts[[length(parts) + 1]] <- unclass(bt)[, seq_len(length(est0)), drop = FALSE]
    done <- done + r
    writeLines(paste(done, B), job$progress)
  }
  draws <- do.call(rbind, parts)
  ok <- apply(draws, 1, function(row) all(is.finite(row[seq_len(n_pt)]) | is.na(est0[seq_len(n_pt)])))
  draws <- draws[ok, , drop = FALSE]
  sm <- boot_summary(draws, est0)
  idx_pt <- seq_len(n_pt)
  res <- list(requested = B, completed = sum(ok), cores = ncores,
              est = list(se = sm$se[idx_pt], pct = sm$pct[idx_pt, , drop = FALSE], bc = sm$bc[idx_pt, , drop = FALSE]))
  pos <- n_pt
  for (tp in types) {
    n <- nrow(standardizedSolution(fit, type = tp, se = FALSE))
    idx <- pos + seq_len(n)
    res[[gsub(".", "_", tp, fixed = TRUE)]] <- list(se = sm$se[idx], pct = sm$pct[idx, , drop = FALSE],
                                                   bc = sm$bc[idx, , drop = FALSE])
    pos <- pos + n
  }
  res
}

# ---------------------------------------------------------------------- EFA
# Exploratory factor analysis with lavaan::efa(), one solution per number of factors.
efa_matrix <- function(std, items, lvs, op, se = FALSE) {
  m <- matrix(NA_real_, length(items), length(lvs), dimnames = list(items, lvs))
  rows <- std[std$op == op & std$lhs %in% lvs & std$rhs %in% items, ]
  for (i in seq_len(nrow(rows))) m[rows$rhs[i], rows$lhs[i]] <- if (se) rows$se[i] else rows$est.std[i]
  m
}

run_efa <- function(job, dat, ord) {
  items <- unlist(job$efa$items)
  res <- list(items = items, solutions = list())
  first_fit <- NULL
  for (k in seq(job$efa$min, job$efa$max)) {
    rot_args <- list(orthogonal = isTRUE(job$efa$orthogonal))
    if (job$efa$rotation == "geomin") rot_args$geomin.epsilon <- job$efa$epsilon[[as.character(k)]]
    if (job$efa$rotation == "oblimin" && !is.null(job$efa$gamma)) rot_args$oblimin.gamma <- job$efa$gamma
    sol <- list(nfactors = k, warnings = character(0))
    set.seed(job$efa$seed)  # the rotation uses random starts: same seed, same solution
    fit <- withCallingHandlers(
      tryCatch(lavaan::efa(data = dat[, items, drop = FALSE], nfactors = k, rotation = job$efa$rotation,
                           rotation.args = rot_args, estimator = job$estimator, ordered = ord,
                           missing = job$missing, mimic = "Mplus", output = "lavaan"),
               error = function(e) { sol$error <<- conditionMessage(e); NULL }),
      warning = function(w) { sol$warnings <<- unique(c(sol$warnings, conditionMessage(w)))
                              invokeRestart("muffleWarning") })
    if (!is.null(fit)) {
      if (is.null(first_fit)) first_fit <- fit
      sol$converged <- lavInspect(fit, "converged")
      if (isTRUE(sol$converged)) {
        sol$fit <- as.list(unclass(fitMeasures(fit)))
        std <- standardizedSolution(fit, type = "std.all", se = TRUE, zstat = TRUE, pvalue = TRUE, ci = FALSE)
        if (is.null(std$se)) {  # e.g. PROMAX: no standard errors for the rotated solution
          std$se <- NA_real_
          sol$no_se <- TRUE
        }
        lvs <- lavNames(fit, "lv")
        L <- efa_matrix(std, items, lvs, "=~")
        Lse <- efa_matrix(std, items, lvs, "=~", se = TRUE)
        phi <- diag(length(lvs)); dimnames(phi) <- list(lvs, lvs)
        phise <- matrix(0, length(lvs), length(lvs), dimnames = list(lvs, lvs))
        cr <- std[std$op == "~~" & std$lhs %in% lvs & std$rhs %in% lvs & std$lhs != std$rhs, ]
        for (i in seq_len(nrow(cr))) {
          phi[cr$lhs[i], cr$rhs[i]] <- phi[cr$rhs[i], cr$lhs[i]] <- cr$est.std[i]
          phise[cr$lhs[i], cr$rhs[i]] <- phise[cr$rhs[i], cr$lhs[i]] <- ifelse(is.na(cr$se[i]), 0, cr$se[i])
        }
        rv <- std[std$op == "~~" & std$lhs == std$rhs & std$lhs %in% items, ]
        rv <- rv[match(items, rv$lhs), ]
        sol$loadings <- unname(L); sol$loadings_se <- unname(Lse)
        sol$phi <- unname(phi); sol$phi_se <- unname(phise)
        sol$resvar <- rv$est.std; sol$resvar_se <- rv$se
        sol$heywood <- any(rv$est.std < 0, na.rm = TRUE)
      }
    }
    sol$warnings <- I(as.character(sol$warnings))
    res$solutions[[length(res$solutions) + 1]] <- sol
  }
  # sample correlation matrix (polychoric for CATEGORICAL), eigenvalues, KMO, Bartlett, parallel analysis
  if (!is.null(first_fit)) {
    ss <- lavInspect(first_fit, "sampstat")
    R <- cov2cor(ss$cov)
    n <- lavInspect(first_fit, "ntotal")
    res$n <- n
    res$eigen <- eigen(R, symmetric = TRUE, only.values = TRUE)$values
    p <- ncol(R)
    set.seed(job$efa$seed)
    iters <- job$efa$parallel
    sims <- t(vapply(seq_len(iters), function(i)
      eigen(stats::cor(matrix(stats::rnorm(n * p), n, p)), symmetric = TRUE, only.values = TRUE)$values,
      numeric(p)))
    res$parallel <- list(iterations = iters, mean = colMeans(sims),
                         p95 = apply(sims, 2, stats::quantile, probs = 0.95, names = FALSE))
    above <- res$eigen > res$parallel$p95
    res$parallel$suggested <- if (above[1]) (if (all(above)) p else which(!above)[1] - 1L) else 0L
    if (requireNamespace("psych", quietly = TRUE)) {
      pd <- utils::packageDescription("psych")
      res$psych_version <- as.character(utils::packageVersion("psych"))
      yr <- substr(c(pd[["Date/Publication"]], pd[["Date"]], "")[1], 1, 4)
      res$psych_year <- if (is.na(yr) || yr == "") NULL else yr
      kmo <- tryCatch(psych::KMO(R), error = function(e) NULL)
      if (!is.null(kmo)) res$kmo <- list(overall = kmo$MSA, items = unname(kmo$MSAi))
      bt <- tryCatch(suppressWarnings(psych::cortest.bartlett(R, n = n)), error = function(e) NULL)
      if (!is.null(bt)) res$bartlett <- list(chisq = bt$chisq, df = bt$df, p = bt$p.value)
    } else {
      out$warnings <<- c(out$warnings, "The R package psych is not installed: KMO and Bartlett's test are skipped.")
    }
  }
  res
}

res <- tryCatch(withCallingHandlers({
  dat <- read.csv(job$data, na.strings = c("NA", ""), check.names = FALSE, stringsAsFactors = FALSE)
  ord <- if (length(job$ordered) > 0) unlist(job$ordered) else NULL
  if (!is.null(job$efa)) {
    out$efa <- run_efa(job, dat, ord)
    out$ntotal <- out$efa$n
    out$converged <- TRUE
  } else {
  grp <- if (!is.null(job$group) && nzchar(job$group)) job$group else NULL
  clu <- if (!is.null(job$cluster) && nzchar(job$cluster)) job$cluster else NULL
  # lavaan >= 0.7-3 computes WLSMV standard errors with an observed-information "bread";
  # "expected" gives the classic standard errors (as in Mplus).
  use_bread <- length(ord) > 0 && packageVersion("lavaan") >= "0.7.3"
  fit <- NULL
  if (use_bread) {
    fit <- tryCatch(lavaan::sem(model = job$model, data = dat, estimator = job$estimator,
                                mimic = "Mplus", missing = job$missing, ordered = ord, group = grp,
                                cluster = clu, information_bread = "expected"),
                    error = function(e) NULL)
  }
  if (is.null(fit)) {
    fit <- lavaan::sem(model = job$model, data = dat, estimator = job$estimator,
                       mimic = "Mplus", missing = job$missing, ordered = ord, group = grp, cluster = clu)
  }

  out$converged <- lavInspect(fit, "converged")
  out$iterations <- lavInspect(fit, "iterations")
  out$nobs <- as.list(lavInspect(fit, "nobs"))
  out$ntotal <- lavInspect(fit, "ntotal")
  out$ngroups <- lavInspect(fit, "ngroups")
  out$group_labels <- lavInspect(fit, "group.label")
  opt <- lavInspect(fit, "options")
  out$estimator <- opt$estimator
  out$se_type <- opt$se
  out$test_type <- opt$test
  out$missing <- opt$missing
  out$names <- list(
    ov_nox = lavNames(fit, "ov.nox"), ov_x = lavNames(fit, "ov.x"),
    ov_ord = lavNames(fit, "ov.ord"), lv = lavNames(fit, "lv"),
    lv_x = lavNames(fit, "lv.x"), eqs_y = lavNames(fit, "eqs.y"),
    ov_ind = lavNames(fit, "ov.ind"))

  pt <- parTable(fit)
  out$partable <- df_rows(pt[, intersect(c("id", "lhs", "op", "rhs", "group", "free", "exo",
                                            "label", "plabel", "est", "se", "user"), names(pt))])

  if (isTRUE(out$converged)) {
    fm <- fitMeasures(fit)
    out$fit <- as.list(unclass(fm))
    std_all <- tryCatch(standardizedSolution(fit, type = "std.all", se = TRUE, zstat = TRUE,
                                             pvalue = TRUE, ci = FALSE), error = function(e) NULL)
    std_lv <- tryCatch(standardizedSolution(fit, type = "std.lv", se = TRUE, zstat = TRUE,
                                            pvalue = TRUE, ci = FALSE), error = function(e) NULL)
    std_nox <- NULL
    if (length(lavNames(fit, "ov.x")) > 0) {
      std_nox <- tryCatch(standardizedSolution(fit, type = "std.nox", se = TRUE, zstat = TRUE,
                                               pvalue = TRUE, ci = FALSE), error = function(e) NULL)
    }
    if (!is.null(std_all)) out$std_all <- df_rows(std_all)
    if (!is.null(std_lv)) out$std_lv <- df_rows(std_lv)
    if (!is.null(std_nox)) out$std_nox <- df_rows(std_nox)
    r2 <- tryCatch(lavInspect(fit, "r2"), error = function(e) NULL)
    if (!is.null(r2)) {
      if (!is.list(r2)) r2 <- list(r2)
      out$r2 <- lapply(r2, function(x) as.list(x))
    }
    if (!is.null(job$modindices)) {
      mi <- tryCatch(modindices(fit, sort. = FALSE, minimum.value = job$modindices),
                     error = function(e) { out$warnings <<- c(out$warnings, paste("Modification indices:", conditionMessage(e))); NULL })
      if (!is.null(mi) && nrow(mi) > 0) out$modindices <- df_rows(mi)
    }
  }
  if (isTRUE(out$converged) && !is.null(job$bootstrap) && job$bootstrap > 0) {
    out$boot <- run_bootstrap(fit, job, out)
  }
  if (isTRUE(job$sampstat)) {
    ss <- lavInspect(fit, "sampstat")
    if (out$ngroups == 1) ss <- list(ss)
    out$sampstat <- lapply(ss, function(g) list(
      cov = mat_list(g$cov), mean = mat_list(g$mean),
      cor = mat_list(tryCatch(cov2cor(g$cov), error = function(e) NULL)),
      th = mat_list(g$th)))
  }
  if (identical(opt$missing, "ml") || identical(opt$missing, "ml.x")) {
    pats <- tryCatch(lavInspect(fit, "patterns"), error = function(e) NULL)
    if (!is.null(pats)) {
      if (!is.list(pats)) pats <- list(pats)
      out$missing_patterns <- sapply(pats, nrow)
    }
    cov <- tryCatch(lavInspect(fit, "coverage"), error = function(e) NULL)
    if (!is.null(cov)) {
      if (!is.list(cov)) cov <- list(cov)
      out$coverage <- lapply(cov, mat_list)
    }
  }
  }  # end of CFA/SEM branch
  TRUE
}, warning = add_warning, error = function(e) {
  calls <- sys.calls()
  out$trace <<- vapply(utils::tail(calls, 8), function(cl) paste(deparse(cl, nlines = 1L), collapse = ""), "")
}), error = function(e) {
  out$error <<- conditionMessage(e)
  FALSE
})

out$warnings <- I(as.character(out$warnings))
writeLines(toJSON(out, auto_unbox = TRUE, digits = NA, na = "null", null = "null",
                  matrix = "rowmajor", dataframe = "rows"), args[2], useBytes = TRUE)
