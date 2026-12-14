from unittest.mock import patch

from fastapi.testclient import TestClient
from flask_jwt_extended import create_access_token

from services.chat_service import ChatService
from test_chat_repository import ChatDatabase

URL = "/api/books/conversations"


class HistoryAPI(ChatDatabase):
    def setUp(self):
        super().setUp()
        from main import app
        self.store = ChatService(self.config, self.repo)
        mock = patch("api.chat.get_store", return_value=self.store)
        mock.start()
        self.addCleanup(mock.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def auth(self, uid=1, role="reader"):
        from libraryms import app
        with app.app_context():
            token = create_access_token(identity="user", additional_claims={"account_id": uid,
                                                                          "account_role": role})
        return {"Authorization": "Bearer " + token}


class HistoryRoutes(HistoryAPI):
    def test_account_create_rename_list_delete(self):
        auth = self.auth()
        response = self.client.post(URL, headers=auth)
        self.assertEqual(response.status_code, 201)
        path = URL + "/" + response.json()["conversation_id"]
        self.assertEqual(self.client.get(path, headers=auth).json()["turns"], [])
        renamed = self.client.patch(path, headers=auth, json={"title": "  科幻  "})
        self.assertEqual(renamed.json()["title"], "科幻")
        self.client.post(URL, headers=auth, json={"title": "推理"})
        page = self.client.get(URL + "?page_size=1", headers=self.auth())
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertTrue(page.json()["has_more"])
        self.assertEqual(len(page.json()["items"]), 1)
        self.assertEqual(self.client.delete(path, headers=auth).status_code, 204)
        self.assertEqual(self.client.get(path, headers=auth).status_code, 404)
        self.assertEqual(self.client.delete(URL, headers=auth).status_code, 204)
        self.assertFalse(self.client.get(URL, headers=auth).json()["items"])

    def test_identity_cannot_be_supplied_by_caller(self):
        self.repo.save(self.owner, "a", None, self.turn())
        auth = self.auth()
        for headers in [self.auth(2), self.auth(1, "admin")]:
            self.assertEqual(self.client.get(URL + "/a", headers=headers).status_code, 404)
            self.assertEqual(self.client.patch(URL + "/a", headers=headers,
                                               json={"title": "x"}).status_code, 404)
            self.assertEqual(self.client.delete(URL + "/a", headers=headers).status_code, 404)
            self.assertEqual(self.client.delete(URL, headers=headers).status_code, 204)
        self.assertEqual(len(self.client.get(URL, headers=auth).json()["items"]), 1)
        for body in [{"title": " "}, {"title": "a" * 51}, {"title": "x", "user_id": 2}]:
            self.assertEqual(self.client.post(URL, headers=auth, json=body).status_code, 422)
        self.assertEqual(self.client.get(URL + "?page_size=101", headers=auth).status_code, 422)
        for method in ("GET", "POST", "DELETE"):
            response = self.client.request(method, URL, headers={"X-Guest-Token": "z" * 42})
            self.assertEqual(response.status_code, 401)

    def test_message_pagination(self):
        for i in range(4):
            self.repo.save(self.owner, "a", i or None, self.turn(str(i)))
        data = self.client.get(URL + "/a?limit=2", headers=self.auth()).json()
        self.assertEqual([item["question"] for item in data["turns"]], ["2", "3"])
        self.assertNotIn("reference_ids", data["turns"][0])
        earlier = self.client.get(URL + "/a?before=" + str(data["next_before"]), headers=self.auth()).json()
        self.assertEqual([item["question"] for item in earlier["turns"]], ["0", "1"])
        self.assertIsNone(earlier["next_before"])
