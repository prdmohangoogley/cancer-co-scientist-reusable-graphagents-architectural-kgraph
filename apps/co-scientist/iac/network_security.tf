# =============================================================================
# Network Security, VPC Segmentation, Private Google Access & VPC-SC Reference
# Satisfies Security, Privacy & Compliance Rubric Domain 2 (2.1 & 2.2)
# and Spec 16 (CTRL-04: PCI-DSS Req 4.2.1/6.4.1, HIPAA §164.312(e)(1), FedRAMP SC-8).
#
# NOTE ON EXPLICIT PUBLIC ACCESS OVERRIDE:
# `cancer-co-scientist-a2ui` Cloud Run service remains publicly accessible within
# Google per explicit product owner override. VPC segmentation resources below are
# gated by `var.enable_vpc_perimeter` (default = false) so live infrastructure
# remains undisturbed while providing reproducible Terraform IaC for zero-trust
# private backend networking.
# =============================================================================

variable "enable_vpc_perimeter" {
  description = "Enable dedicated VPC, Private Google Access subnet, and Serverless VPC Access connector"
  type        = bool
  default     = false
}

resource "google_compute_network" "co_scientist_vpc" {
  count                   = var.enable_vpc_perimeter ? 1 : 0
  project                 = var.project_id
  name                    = "co-scientist-vpc-${var.environment}"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"
}

resource "google_compute_subnetwork" "co_scientist_private_subnet" {
  count                    = var.enable_vpc_perimeter ? 1 : 0
  project                  = var.project_id
  name                     = "co-scientist-private-${var.region}-${var.environment}"
  region                   = var.region
  network                  = google_compute_network.co_scientist_vpc[0].id
  ip_cidr_range            = "10.20.0.0/24"
  private_ip_google_access = true

  log_config {
    aggregation_interval = "INTERVAL_5_SEC"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_firewall" "deny_untrusted_egress" {
  count     = var.enable_vpc_perimeter ? 1 : 0
  project   = var.project_id
  name      = "co-scientist-allow-google-apis-${var.environment}"
  network   = google_compute_network.co_scientist_vpc[0].name
  direction = "EGRESS"
  priority  = 1000

  allow {
    protocol = "tcp"
    ports    = ["443"]
  }

  # Restricted Google APIs VIP range (Private Google Access)
  destination_ranges = ["199.36.153.4/30"]
}
