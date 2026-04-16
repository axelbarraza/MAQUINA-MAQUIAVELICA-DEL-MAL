// Dashboard functionality

const API_BASE = 'http://localhost:8000/api';
let currentLeads = [];

// Inicialización
document.addEventListener('DOMContentLoaded', function () {
    initDashboard();
    loadStats();
    loadRecentLeads();
    setupEventListeners();
    updateTimestamp();

    // Actualizar timestamp cada minuto
    setInterval(updateTimestamp, 60000);
});

function initDashboard() {
    console.log('Dashboard inicializado');
    updateStatus();
}

function setupEventListeners() {
    // Formulario de búsqueda
    const searchForm = document.getElementById('searchForm');
    if (searchForm) {
        searchForm.addEventListener('submit', function (e) {
            e.preventDefault();
            performSearch();
        });
    }

    // Control de radio
    const radiusInput = document.getElementById('searchRadius');
    if (radiusInput) {
        radiusInput.addEventListener('input', function () {
            document.getElementById('radiusValue').textContent = this.value + ' km';
        });
    }

    // Búsqueda global
    const globalSearch = document.getElementById('globalSearch');
    if (globalSearch) {
        globalSearch.addEventListener('keypress', function (e) {
            if (e.key === 'Enter') {
                searchLeads(this.value);
            }
        });
    }
}

// Cargar estadísticas
async function loadStats() {
    try {
        const response = await fetch(`${API_BASE}/leads/estadisticas`);
        const data = await response.json();

        if (data.success) {
            updateStatsDisplay(data.data);
        }
    } catch (error) {
        console.error('Error cargando estadísticas:', error);
        showStatsError();
    }
}

function updateStatsDisplay(stats) {
    const statsGrid = document.getElementById('statsGrid');
    if (!statsGrid) return;

    statsGrid.innerHTML = `
        <div class="stat-card">
            <div class="stat-icon">
                <i class="fas fa-users"></i>
            </div>
            <h3>${stats.total_leads}</h3>
            <p>Total Leads</p>
        </div>
        
        <div class="stat-card">
            <div class="stat-icon">
                <i class="fas fa-globe"></i>
            </div>
            <h3>${stats.sin_sitio_web}</h3>
            <p>Sin Sitio Web</p>
        </div>
        
        <div class="stat-card">
            <div class="stat-icon">
                <i class="fas fa-clock"></i>
            </div>
            <h3>${stats.pendientes}</h3>
            <p>Pendientes</p>
        </div>
        
        <div class="stat-card">
            <div class="stat-icon">
                <i class="fas fa-chart-line"></i>
            </div>
            <h3>${Math.round((stats.sin_sitio_web / stats.total_leads) * 100) || 0}%</h3>
            <p>Oportunidad</p>
        </div>
    `;
}

function showStatsError() {
    const statsGrid = document.getElementById('statsGrid');
    if (statsGrid) {
        statsGrid.innerHTML = `
            <div class="stat-card">
                <h3>0</h3>
                <p>Total Leads</p>
            </div>
            <div class="stat-card">
                <h3>0</h3>
                <p>Sin Sitio Web</p>
            </div>
            <div class="stat-card">
                <h3>0</h3>
                <p>Pendientes</p>
            </div>
        `;
    }
}

// Cargar leads recientes
async function loadRecentLeads() {
    try {
        const container = document.getElementById('recentLeads');
        if (!container) return;

        container.innerHTML = '<div class="loading"><i class="fas fa-spinner fa-spin"></i> Cargando...</div>';

        const response = await fetch(`${API_BASE}/leads?limit=5`);
        const data = await response.json();

        if (data.success && data.data.length > 0) {
            displayRecentLeads(data.data);
        } else {
            container.innerHTML = '<p class="no-data">No hay leads recientes</p>';
        }
    } catch (error) {
        console.error('Error cargando leads:', error);
        const container = document.getElementById('recentLeads');
        if (container) {
            container.innerHTML = '<p class="error">Error cargando leads</p>';
        }
    }
}

function displayRecentLeads(leads) {
    const container = document.getElementById('recentLeads');
    if (!container) return;

    container.innerHTML = leads.map(lead => `
        <div class="lead-item">
            <div class="lead-info">
                <h4>${lead.nombre}</h4>
                <div class="lead-meta">
                    <span><i class="fas fa-map-marker-alt"></i> ${lead.ciudad || 'N/A'}</span>
                    <span><i class="fas fa-star"></i> ${lead.calificacion || 'N/A'}</span>
                    <span class="${lead.tiene_web ? 'has-web' : 'no-web'}">
                        ${lead.tiene_web ? 'Con web' : 'Sin web'}
                    </span>
                </div>
            </div>
            <div class="lead-actions">
                <button class="btn-small btn-view" onclick="viewLead(${lead.id})">
                    <i class="fas fa-eye"></i>
                </button>
            </div>
        </div>
    `).join('');
}

// Realizar búsqueda
async function performSearch() {
    const location = document.getElementById('searchLocation').value.trim();
    if (!location) {
        showToast('Ingresa una ubicación', 'warning');
        return;
    }

    const radius = document.getElementById('searchRadius').value;
    const searchBtn = document.getElementById('searchBtn');

    // Guardar estado original del botón
    const originalHtml = searchBtn.innerHTML;
    const originalDisabled = searchBtn.disabled;

    try {
        // Mostrar estado de carga
        searchBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Buscando...';
        searchBtn.disabled = true;

        // Enviar búsqueda
        const formData = new FormData();
        formData.append('ubicacion', location);
        formData.append('radio_km', radius);

        const response = await fetch(`${API_BASE}/leads/buscar`, {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.success) {
            showToast(data.message, 'success');

            // Actualizar datos
            await Promise.all([
                loadStats(),
                loadRecentLeads()
            ]);

            // Mostrar resultados
            if (data.data && data.data.length > 0) {
                showSearchResults(data.data, location);
            }
        } else {
            showToast(data.message, 'error');
        }

    } catch (error) {
        console.error('Error en búsqueda:', error);
        showToast('Error en la búsqueda: ' + error.message, 'error');
    } finally {
        // Restaurar botón
        searchBtn.innerHTML = originalHtml;
        searchBtn.disabled = originalDisabled;
    }
}

function showSearchResults(results, location) {
    const modalBody = `
        <div class="search-results">
            <h4>Resultados en ${location}</h4>
            <p>Se encontraron ${results.length} nuevos leads sin sitio web.</p>
            
            <div class="results-list">
                ${results.map((lead, index) => `
                    <div class="result-item">
                        <h5>${index + 1}. ${lead.nombre}</h5>
                        <p><i class="fas fa-phone"></i> ${lead.telefono || 'Sin teléfono'}</p>
                        <p><i class="fas fa-map-marker-alt"></i> ${lead.direccion || 'Sin dirección'}</p>
                    </div>
                `).join('')}
            </div>
            
            <div class="modal-actions">
                <button class="btn-primary" onclick="closeModal()">
                    <i class="fas fa-check"></i> Entendido
                </button>
            </div>
        </div>
    `;

    showModal('Resultados de Búsqueda', modalBody);
}

// Navegación entre secciones
function loadSection(section) {
    // Ocultar todas las secciones
    document.querySelectorAll('.content-section').forEach(el => {
        el.classList.remove('active');
    });

    // Mostrar sección seleccionada
    const targetSection = document.getElementById(section + 'Section');
    if (targetSection) {
        targetSection.classList.add('active');

        // Actualizar título
        const titles = {
            'dashboard': 'Dashboard Principal',
            'leads': 'Gestión de Leads',
            'search': 'Búsqueda de Leads',
            'export': 'Exportar Datos'
        };

        const title = document.getElementById('pageTitle');
        if (title) {
            title.textContent = titles[section] || 'Dashboard';
        }

        // Cargar contenido específico
        if (section === 'leads') {
            loadAllLeads();
        }
    }

    // Actualizar navegación activa
    document.querySelectorAll('.nav-link').forEach(link => {
        link.classList.remove('active');
    });

    const activeLink = document.querySelector(`.nav-link[onclick*="${section}"]`);
    if (activeLink) {
        activeLink.classList.add('active');
    }
}

// Cargar todos los leads
async function loadAllLeads() {
    try {
        const tbody = document.getElementById('leadsTableBody');
        if (!tbody) return;

        tbody.innerHTML = '<tr><td colspan="8" class="loading"><i class="fas fa-spinner fa-spin"></i> Cargando leads...</td></tr>';

        const response = await fetch(`${API_BASE}/leads?limit=100`);
        const data = await response.json();

        if (data.success) {
            currentLeads = data.data;
            displayAllLeads(currentLeads);
        }
    } catch (error) {
        console.error('Error cargando leads:', error);
        const tbody = document.getElementById('leadsTableBody');
        if (tbody) {
            tbody.innerHTML = '<tr><td colspan="8" class="error">Error cargando leads</td></tr>';
        }
    }
}

function displayAllLeads(leads) {
    const tbody = document.getElementById('leadsTableBody');
    if (!tbody) return;

    if (leads.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="no-data">No hay leads registrados</td></tr>';
        return;
    }

    tbody.innerHTML = leads.map(lead => `
        <tr>
            <td><strong>${lead.nombre}</strong></td>
            <td>${lead.telefono || 'No disponible'}</td>
            <td>${lead.ciudad || 'N/A'}</td>
            <td>${lead.calificacion ? '⭐ '.repeat(Math.round(lead.calificacion)) : 'N/A'}</td>
            <td>
                ${lead.sitio_web ?
            `<a href="${lead.sitio_web}" target="_blank">Visitar</a>` :
            '<span class="no-web">SIN WEB</span>'
        }
            </td>
            <td>
                <select class="status-select" onchange="updateLeadStatus(${lead.id}, this.value)" 
                        style="background: ${getStatusColor(lead.estado)}">
                    <option value="pendiente" ${lead.estado === 'pendiente' ? 'selected' : ''}>Pendiente</option>
                    <option value="contactado" ${lead.estado === 'contactado' ? 'selected' : ''}>Contactado</option>
                    <option value="reunión agendada" ${lead.estado === 'reunión agendada' ? 'selected' : ''}>Reunión Agendada</option>
                    <option value="propuesta enviada" ${lead.estado === 'propuesta enviada' ? 'selected' : ''}>Propuesta Enviada</option>
                    <option value="ganado" ${lead.estado === 'ganado' ? 'selected' : ''}>Ganado</option>
                </select>
            </td>
            <td>${'⭐'.repeat(lead.prioridad || 1)}</td>
            <td>
                <button class="btn-small btn-view" onclick="viewLeadDetails(${lead.id})" title="Ver detalles">
                    <i class="fas fa-eye"></i>
                </button>
                <button class="btn-small btn-contact" onclick="contactLead(${lead.id})" title="Contactar">
                    <i class="fas fa-phone"></i>
                </button>
            </td>
        </tr>
    `).join('');
}

function getStatusColor(status) {
    const colors = {
        'pendiente': '#fff3cd',
        'contactado': '#cce5ff',
        'reunión agendada': '#d4edda',
        'propuesta enviada': '#f8d7da',
        'ganado': '#d1ecf1'
    };
    return colors[status] || '#f8f9fa';
}

// Funciones de leads
async function updateLeadStatus(leadId, status) {
    try {
        const formData = new FormData();
        formData.append('estado', status);

        const response = await fetch(`${API_BASE}/leads/${leadId}/estado`, {
            method: 'PUT',
            body: formData
        });

        const data = await response.json();
        if (data.success) {
            showToast('Estado actualizado', 'success');
            loadStats(); // Actualizar estadísticas
        }
    } catch (error) {
        console.error('Error actualizando estado:', error);
        showToast('Error actualizando estado', 'error');
    }
}

async function viewLeadDetails(leadId) {
    try {
        const response = await fetch(`${API_BASE}/leads`);
        const data = await response.json();

        if (data.success) {
            const lead = data.data.find(l => l.id === leadId);
            if (lead) {
                showLeadModal(lead);
            }
        }
    } catch (error) {
        console.error('Error cargando detalles:', error);
        showToast('Error cargando detalles', 'error');
    }
}

function showLeadModal(lead) {
    const modalBody = `
        <div class="lead-details">
            <div class="detail-section">
                <h4>${lead.nombre}</h4>
                <p><strong>Estado:</strong> ${lead.estado}</p>
                <p><strong>Prioridad:</strong> ${'⭐'.repeat(lead.prioridad || 1)}</p>
            </div>
            
            <div class="detail-section">
                <h5><i class="fas fa-info-circle"></i> Información</h5>
                <p><strong>Teléfono:</strong> ${lead.telefono || 'No disponible'}</p>
                <p><strong>Dirección:</strong> ${lead.direccion || 'No disponible'}</p>
                <p><strong>Ciudad:</strong> ${lead.ciudad || 'No disponible'}</p>
                <p><strong>Calificación:</strong> ${lead.calificacion || 'N/A'}</p>
                <p><strong>Sitio Web:</strong> ${lead.sitio_web ?
            `<a href="${lead.sitio_web}" target="_blank">${lead.sitio_web}</a>` :
            '<span style="color: #dc3545; font-weight: bold;">SIN SITIO WEB</span>'
        }</p>
            </div>
            
            <div class="detail-section">
                <h5><i class="fas fa-calendar"></i> Fechas</h5>
                <p><strong>Descubierto:</strong> ${new Date(lead.fecha_descubrimiento).toLocaleDateString()}</p>
            </div>
        </div>
    `;

    showModal(`Lead: ${lead.nombre}`, modalBody);
}

function contactLead(leadId) {
    const lead = currentLeads.find(l => l.id === leadId);
    if (lead && lead.telefono) {
        window.open(`tel:${lead.telefono}`, '_blank');
        showToast(`Llamando a ${lead.nombre}`, 'info');
    } else {
        showToast('Este lead no tiene teléfono registrado', 'warning');
    }
}

// Utilidades de UI
function showModal(title, content) {
    const modal = document.getElementById('leadModal');
    const titleEl = document.getElementById('modalTitle');
    const bodyEl = document.getElementById('modalBody');

    if (modal && titleEl && bodyEl) {
        titleEl.textContent = title;
        bodyEl.innerHTML = content;
        modal.classList.add('active');
    }
}

function closeModal() {
    const modal = document.getElementById('leadModal');
    if (modal) {
        modal.classList.remove('active');
    }
}

function clearSearch() {
    document.getElementById('searchLocation').value = '';
    document.getElementById('searchRadius').value = 10;
    document.getElementById('radiusValue').textContent = '10 km';
}

function quickSearch() {
    const locations = ['Puebla', 'Guadalajara', 'Monterrey', 'Querétaro', 'Mérida'];
    const randomLocation = locations[Math.floor(Math.random() * locations.length)];

    document.getElementById('searchLocation').value = randomLocation;
    showToast(`Ubicación sugerida: ${randomLocation}`, 'info');
}

function updateStatus() {
    const statusElement = document.getElementById('statusText');
    if (statusElement) {
        statusElement.textContent = 'Sistema operativo';
        statusElement.style.color = '#28a745';
    }
}

function updateTimestamp() {
    const timestampEl = document.getElementById('timestamp');
    if (timestampEl) {
        const now = new Date();
        timestampEl.textContent = now.toLocaleTimeString('es-ES', {
            hour: '2-digit',
            minute: '2-digit'
        });
    }
}

function logout() {
    if (confirm('¿Cerrar sesión?')) {
        window.location.href = '/';
    }
}

// Filtros
async function filterLeads() {
    const status = document.getElementById('filterStatus').value;
    const priority = document.getElementById('filterPriority').value;

    try {
        let url = `${API_BASE}/leads?limit=100`;
        if (status) url += `&estado=${status}`;

        const response = await fetch(url);
        const data = await response.json();

        if (data.success) {
            let filtered = data.data;

            if (priority) {
                filtered = filtered.filter(lead => lead.prioridad == priority);
            }

            displayAllLeads(filtered);
        }
    } catch (error) {
        console.error('Error filtrando leads:', error);
    }
}

function searchLeads(query) {
    if (!query.trim()) return;

    const filtered = currentLeads.filter(lead =>
        lead.nombre.toLowerCase().includes(query.toLowerCase()) ||
        (lead.ciudad && lead.ciudad.toLowerCase().includes(query.toLowerCase()))
    );

    if (filtered.length > 0) {
        displayAllLeads(filtered);
        showToast(`Encontrados ${filtered.length} leads`, 'info');
    } else {
        showToast('No se encontraron leads', 'warning');
    }
}

function refreshLeads() {
    loadRecentLeads();
    showToast('Leads actualizados', 'success');
}

function exportLeads() {
    showToast('Función de exportación en desarrollo', 'info');
}