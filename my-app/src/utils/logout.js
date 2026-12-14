import { saveChat } from '../api/chat';

export default function logout() {
    saveChat(null);
    localStorage.removeItem('loggedUser');
    localStorage.removeItem('loggedToken');
    localStorage.removeItem('admin');
}
