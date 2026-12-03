# Infra du projet sur GCP : un petit cluster GKE + un registre pour nos images.
#   terraform init && terraform apply     (crée tout, ~6 min)
#   terraform destroy                     (supprime tout : à faire après chaque séance)

variable "projet" { default = "project-541d9770-80de-487d-bd3" }
variable "zone"   { default = "europe-west3-a" } # Francfort
variable "region" { default = "europe-west3" }

provider "google-beta" {
  project     = var.projet
  region      = var.region
  credentials = file("~/.gcp/terraform-esgischool-k8s.json")
}

# Le "control plane" (le cerveau de Kubernetes), géré par Google.
resource "google_container_cluster" "arbitrag" {
  provider                 = google-beta
  name                     = "arbitrag-cluster"
  location                 = var.zone
  deletion_protection      = false
  remove_default_node_pool = true
  initial_node_count       = 1
}

# Les machines qui font tourner nos Pods. 1 nœud suffit pour 3 petits tiers.
resource "google_container_node_pool" "noeuds" {
  provider   = google-beta
  name       = "arbitrag-nodes"
  location   = var.zone
  cluster    = google_container_cluster.arbitrag.name
  node_count = 1

  node_config {
    machine_type = "e2-standard-2" # 2 vCPU, 8 Go
    disk_size_gb = 30
    oauth_scopes = ["https://www.googleapis.com/auth/cloud-platform"]
  }
}

# Le registre où on pousse arbitrag-api et arbitrag-front.
resource "google_artifact_registry_repository" "images" {
  provider      = google-beta
  location      = var.region
  repository_id = "arbitrag"
  format        = "DOCKER"
}

output "registre" {
  value = "${var.region}-docker.pkg.dev/${var.projet}/arbitrag"
}

# Les nœuds tournent avec le compte de service Compute par défaut :
# on lui donne le droit de lire (pull) les images du registre, sinon 403.
data "google_project" "courant" { provider = google-beta }

resource "google_artifact_registry_repository_iam_member" "noeuds_lisent" {
  provider   = google-beta
  location   = google_artifact_registry_repository.images.location
  repository = google_artifact_registry_repository.images.name
  role       = "roles/artifactregistry.reader"
  member     = "serviceAccount:${data.google_project.courant.number}-compute@developer.gserviceaccount.com"
}
