// Autenticación básica
class Auth {
    constructor() {
        this.currentUser = null;
        this.init();
    }

    init() {
        const savedUser = localStorage.getItem('leadfinder_user');
        if (savedUser) {
            try {
                this.currentUser = JSON.parse(savedUser);
            } catch (e) {
                console.error('Error parsing user:', e);
                this.logout();
            }
        }
    }

    login(username, password) {
        // En producción, esto se comunicaría con el backend
        const validUsers = [
            { username: 'admin', password: 'admin123', name: 'Administrador', role: 'admin' }
        ];

        const user = validUsers.find(u =>
            u.username === username && u.password === password
        );

        if (user) {
            this.currentUser = {
                username: user.username,
                name: user.name,
                role: user.role,
                loginTime: new Date().toISOString()
            };

            localStorage.setItem('leadfinder_user', JSON.stringify(this.currentUser));
            return { success: true, user: this.currentUser };
        }

        return { success: false, message: 'Credenciales incorrectas' };
    }

    logout() {
        this.currentUser = null;
        localStorage.removeItem('leadfinder_user');
        window.location.href = '/';
    }

    isAuthenticated() {
        return this.currentUser !== null;
    }
}

// Instancia global
window.auth = new Auth();