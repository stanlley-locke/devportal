// Import Socket.IO and Bootstrap
const io = require("socket.io-client")
const bootstrap = require("bootstrap")

// Initialize Socket.IO
const socket = io()

socket.on("connect", () => {
  console.log("[v0] Connected to server")

  // Join current project room if on project page
  const projectId = getProjectIdFromUrl()
  if (projectId) {
    socket.emit("join_project", { project_id: projectId })
  }
})

socket.on("disconnect", () => {
  console.log("[v0] Disconnected from server")
})

socket.on("project_update", (data) => {
  console.log("[v0] Project update received:", data)

  switch (data.update_type) {
    case "status_update":
      updateProjectStatus(data.project_id, data.data.status, data.data.progress)
      showNotification(
        "Project Updated",
        `Status changed to ${data.data.status.replace("_", " ")} by ${data.data.updated_by}`,
        "info",
      )
      break

    case "task_update":
      updateTaskStatus(data.data.task_id, data.data.new_status)
      updateProjectProgress(data.project_id, data.data.progress)
      showNotification(
        "Task Updated",
        `"${data.data.task_title}" marked as ${data.data.new_status.replace("_", " ")}`,
        "success",
      )
      break

    case "project_accepted":
      updateProjectStatus(data.project_id, "accepted")
      showNotification("Project Accepted", `Project accepted by ${data.data.developer}`, "success")
      break

    case "file_upload":
      showNotification("File Uploaded", `${data.data.uploaded_by} uploaded: ${data.data.filename}`, "info")
      // Refresh file list if on project page
      if (window.location.pathname.includes("/projects/view/")) {
        setTimeout(() => location.reload(), 1000)
      }
      break
  }
})

socket.on("user_notification", (data) => {
  console.log("[v0] User notification received:", data)

  showNotification(getNotificationTitle(data.type), data.message, getNotificationLevel(data.type))

  // Update UI based on notification type
  switch (data.type) {
    case "new_project":
      // Refresh dashboard if developer is on dashboard page
      if (window.location.pathname.includes("/dashboard")) {
        setTimeout(() => location.reload(), 2000)
      }
      break

    case "project_accepted":
    case "status_change":
    case "progress_update":
      // Update project cards if on main page
      if (window.location.pathname === "/" || window.location.pathname === "/index") {
        updateProjectCard(data.data.project_id, data.data)
      }
      break
  }
})

function updateProjectStatus(projectId, status, progress) {
  // Update status badge
  const statusBadge = document.querySelector(`[data-project-id="${projectId}"] .badge`)
  if (statusBadge) {
    statusBadge.className = `badge bg-${getStatusColor(status)}`
    statusBadge.textContent = status
      .replace("_", " ")
      .split(" ")
      .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
      .join(" ")
  }

  // Update progress bar if progress is provided
  if (progress !== undefined) {
    updateProjectProgress(projectId, progress)
  }
}

function updateTaskStatus(taskId, status) {
  const taskSelect = document.querySelector(`[data-task-id="${taskId}"]`)
  if (taskSelect) {
    taskSelect.value = status
  }
}

function updateProjectProgress(projectId, progress) {
  const progressBar = document.querySelector(`[data-project-id="${projectId}"] .progress-bar`)
  if (progressBar) {
    progressBar.style.width = `${progress}%`
    progressBar.textContent = `${progress}%`
    progressBar.setAttribute("aria-valuenow", progress)
  }

  // Update any standalone progress displays
  const progressText = document.querySelector(`[data-project-id="${projectId}"] .progress-text`)
  if (progressText) {
    progressText.textContent = `${progress}% Complete`
  }
}

function updateProjectCard(projectId, data) {
  const projectCard = document.querySelector(`[data-project-id="${projectId}"]`)
  if (projectCard && data.progress !== undefined) {
    updateProjectProgress(projectId, data.progress)
  }
  if (projectCard && data.new_status) {
    updateProjectStatus(projectId, data.new_status)
  }
}

function getProjectIdFromUrl() {
  const path = window.location.pathname
  const match = path.match(/\/projects\/view\/(\d+)/)
  return match ? Number.parseInt(match[1]) : null
}

function getStatusColor(status) {
  const colors = {
    pending: "secondary",
    accepted: "info",
    in_progress: "primary",
    review: "warning",
    completed: "success",
    cancelled: "danger",
  }
  return colors[status] || "secondary"
}

function getNotificationTitle(type) {
  const titles = {
    new_project: "New Project",
    project_accepted: "Project Accepted",
    status_change: "Status Update",
    progress_update: "Progress Update",
    task_completed: "Task Completed",
    file_uploaded: "File Uploaded",
    project_updated: "Project Updated",
  }
  return titles[type] || "Notification"
}

function getNotificationLevel(type) {
  const levels = {
    new_project: "info",
    project_accepted: "success",
    status_change: "info",
    progress_update: "info",
    task_completed: "success",
    file_uploaded: "info",
    project_updated: "warning",
  }
  return levels[type] || "info"
}

function showNotification(title, message, type = "info") {
  const alertClass = type === "error" ? "alert-danger" : `alert-${type}`
  const iconClass =
    type === "success"
      ? "fa-check-circle"
      : type === "error"
        ? "fa-exclamation-triangle"
        : type === "warning"
          ? "fa-exclamation-circle"
          : "fa-info-circle"

  const notification = `
        <div class="alert ${alertClass} alert-dismissible fade show notification-toast" role="alert" style="position: fixed; top: 20px; right: 20px; z-index: 9999; min-width: 300px;">
            <i class="fas ${iconClass} me-2"></i>
            <strong>${title}:</strong> ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        </div>
    `

  document.body.insertAdjacentHTML("beforeend", notification)

  // Auto-dismiss after 5 seconds
  setTimeout(() => {
    const alert = document.querySelector(".notification-toast")
    if (alert) {
      alert.remove()
    }
  }, 5000)
}

function updateMessageCount() {
  // Update message count in navigation or dashboard
  const messageCount = document.querySelector(".message-count")
  if (messageCount) {
    const current = Number.parseInt(messageCount.textContent) || 0
    messageCount.textContent = current + 1
  }
}

// Initialize tooltips and popovers
document.addEventListener("DOMContentLoaded", () => {
  // Bootstrap tooltips
  const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'))
  tooltipTriggerList.map((tooltipTriggerEl) => new bootstrap.Tooltip(tooltipTriggerEl))

  // Auto-refresh project status every 30 seconds (fallback for Socket.IO)
  if (window.location.pathname.includes("dashboard") || window.location.pathname === "/") {
    setInterval(refreshProjectStatus, 30000)
  }

  addConnectionStatusIndicator()
})

function refreshProjectStatus() {
  // Fetch updated project status via AJAX (fallback)
  fetch("/projects/api/status")
    .then((response) => response.json())
    .then((data) => {
      data.projects.forEach((project) => {
        updateProjectProgress(project.id, project.progress_percentage)
        updateProjectStatus(project.id, project.status)
      })
    })
    .catch((error) => console.error("Error refreshing project status:", error))
}

function addConnectionStatusIndicator() {
  const indicator = document.createElement("div")
  indicator.id = "connection-status"
  indicator.style.cssText = `
        position: fixed;
        bottom: 20px;
        right: 20px;
        padding: 8px 12px;
        border-radius: 20px;
        font-size: 12px;
        z-index: 1000;
        transition: all 0.3s ease;
    `
  document.body.appendChild(indicator)

  function updateConnectionStatus(connected) {
    if (connected) {
      indicator.className = "bg-success text-white"
      indicator.innerHTML = '<i class="fas fa-wifi me-1"></i>Connected'
      setTimeout(() => (indicator.style.opacity = "0"), 2000)
    } else {
      indicator.className = "bg-danger text-white"
      indicator.innerHTML = '<i class="fas fa-wifi me-1"></i>Disconnected'
      indicator.style.opacity = "1"
    }
  }

  socket.on("connect", () => updateConnectionStatus(true))
  socket.on("disconnect", () => updateConnectionStatus(false))
}
