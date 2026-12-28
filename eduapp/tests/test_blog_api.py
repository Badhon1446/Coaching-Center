from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from eduapp.models import AuthUser, BlogComment, BlogPost, Teacher

PASSWORD = 'StrongPassword123!'


class BlogAPISecurityTests(APITestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Super Admin',
        )
        self.teacher_a_user = AuthUser.objects.create_user(
            email='teachera@example.com',
            password=PASSWORD,
            name='Teacher A',
        )
        self.teacher_a = Teacher.objects.create(
            user=self.teacher_a_user,
            designation='Senior Lecturer',
        )
        self.teacher_b_user = AuthUser.objects.create_user(
            email='teacherb@example.com',
            password=PASSWORD,
            name='Teacher B',
        )
        self.teacher_b = Teacher.objects.create(
            user=self.teacher_b_user,
            designation='Lecturer',
        )
        self.student_a = AuthUser.objects.create_user(
            email='studenta@example.com',
            password=PASSWORD,
            name='Student A',
        )
        self.student_b = AuthUser.objects.create_user(
            email='studentb@example.com',
            password=PASSWORD,
            name='Student B',
        )

        self.pub_post_a = BlogPost.objects.create(
            author=self.teacher_a,
            title='Published A',
            content='Public content A',
            status=BlogPost.Status.PUBLISHED,
        )
        self.draft_post_a = BlogPost.objects.create(
            author=self.teacher_a,
            title='Draft A',
            content='Secret draft A',
            status=BlogPost.Status.DRAFT,
        )
        self.draft_post_b = BlogPost.objects.create(
            author=self.teacher_b,
            title='Draft B',
            content='Secret draft B',
            status=BlogPost.Status.DRAFT,
        )

        self.pub_comment = BlogComment.objects.create(
            post=self.pub_post_a,
            user=self.student_a,
            content='Student A comment',
        )
        self.draft_comment = BlogComment.objects.create(
            post=self.draft_post_a,
            user=self.teacher_a_user,
            content='Comment on draft',
        )

        self.post_list_url = reverse('blogpost-list')
        self.comment_list_url = reverse('blogcomment-list')

    def _post_detail(self, post):
        return reverse('blogpost-detail', args=[post.id])

    def _comment_detail(self, comment):
        return reverse('blogcomment-detail', args=[comment.id])

    def test_draft_posts_hidden_from_others(self):
        # Anonymous
        resp = self.client.get(self.post_list_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        ids = {item['id'] for item in resp.data}
        self.assertEqual(ids, {self.pub_post_a.id})
        self.assertEqual(self.client.get(self._post_detail(self.draft_post_a)).status_code, status.HTTP_404_NOT_FOUND)

        # Student
        self.client.force_authenticate(user=self.student_a)
        resp = self.client.get(self.post_list_url)
        ids = {item['id'] for item in resp.data}
        self.assertEqual(ids, {self.pub_post_a.id})
        self.assertEqual(self.client.get(self._post_detail(self.draft_post_a)).status_code, status.HTTP_404_NOT_FOUND)

        # Teacher A sees published + own draft only
        self.client.force_authenticate(user=self.teacher_a_user)
        resp = self.client.get(self.post_list_url)
        ids = {item['id'] for item in resp.data}
        self.assertEqual(ids, {self.pub_post_a.id, self.draft_post_a.id})
        self.assertEqual(self.client.get(self._post_detail(self.draft_post_a)).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(self._post_detail(self.draft_post_b)).status_code, status.HTTP_404_NOT_FOUND)

        # Superuser sees all posts including all drafts
        self.client.force_authenticate(user=self.superuser)
        resp = self.client.get(self.post_list_url)
        ids = {item['id'] for item in resp.data}
        self.assertEqual(ids, {self.pub_post_a.id, self.draft_post_a.id, self.draft_post_b.id})

    def test_draft_comments_hidden_from_others(self):
        # Anonymous & student & other teacher only see comment on published post
        for user in [None, self.student_a, self.teacher_b_user]:
            self.client.force_authenticate(user=user)
            resp = self.client.get(self.comment_list_url)
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            ids = {item['id'] for item in resp.data}
            self.assertEqual(ids, {self.pub_comment.id})
            self.assertEqual(
                self.client.get(self._comment_detail(self.draft_comment)).status_code,
                status.HTTP_404_NOT_FOUND,
            )

        # Draft post author and superuser see draft comment
        for user in [self.teacher_a_user, self.superuser]:
            self.client.force_authenticate(user=user)
            resp = self.client.get(self.comment_list_url)
            ids = {item['id'] for item in resp.data}
            self.assertEqual(ids, {self.pub_comment.id, self.draft_comment.id})

    def test_only_teachers_can_create_posts(self):
        payload = {'title': 'New Post', 'content': 'Body text', 'status': BlogPost.Status.DRAFT}

        # Anonymous
        resp = self.client.post(self.post_list_url, payload)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        # Student
        self.client.force_authenticate(user=self.student_a)
        resp = self.client.post(self.post_list_url, payload)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        # Superuser without teacher profile
        self.client.force_authenticate(user=self.superuser)
        resp = self.client.post(self.post_list_url, payload)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        # Teacher
        self.client.force_authenticate(user=self.teacher_a_user)
        resp = self.client.post(self.post_list_url, payload)
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        created = BlogPost.objects.get(id=resp.data['id'])
        self.assertEqual(created.author, self.teacher_a)

    def test_only_owner_or_superuser_can_edit_or_delete_posts(self):
        url = self._post_detail(self.pub_post_a)

        # Anonymous, student, and other teacher cannot edit or delete
        for user in [None, self.student_a, self.teacher_b_user]:
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.patch(url, {'title': 'Hacked'}).status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)

        # Other teacher cannot edit/delete draft either (hidden -> 404)
        self.client.force_authenticate(user=self.teacher_b_user)
        self.assertEqual(
            self.client.patch(self._post_detail(self.draft_post_a), {'title': 'Hacked'}).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Owner teacher can edit
        self.client.force_authenticate(user=self.teacher_a_user)
        resp = self.client.patch(url, {'title': 'Updated By Owner'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.pub_post_a.refresh_from_db()
        self.assertEqual(self.pub_post_a.title, 'Updated By Owner')

        # Superuser can edit and delete any post (including draft)
        self.client.force_authenticate(user=self.superuser)
        resp = self.client.patch(self._post_detail(self.draft_post_b), {'title': 'Admin Edited'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(self._post_detail(self.draft_post_b)).status_code, status.HTTP_204_NO_CONTENT)

        # Owner teacher can delete own post
        self.client.force_authenticate(user=self.teacher_a_user)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)

    def test_comment_create_and_owner_or_superuser_edit_delete(self):
        # Anonymous cannot create
        resp = self.client.post(self.comment_list_url, {'post': self.pub_post_a.id, 'content': 'Hi'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        # Authenticated cannot comment on draft post
        self.client.force_authenticate(user=self.student_b)
        resp = self.client.post(self.comment_list_url, {'post': self.draft_post_a.id, 'content': 'Hi draft'})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Authenticated can comment on published post
        resp = self.client.post(self.comment_list_url, {'post': self.pub_post_a.id, 'content': 'Nice post'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        # Another student or post author (non-owner) cannot edit/delete Student A's comment
        url = self._comment_detail(self.pub_comment)
        for user in [None, self.student_b, self.teacher_a_user]:
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.patch(url, {'content': 'Tamper'}).status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)

        # Owner can edit own comment
        self.client.force_authenticate(user=self.student_a)
        resp = self.client.patch(url, {'content': 'Edited by owner'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.pub_comment.refresh_from_db()
        self.assertEqual(self.pub_comment.content, 'Edited by owner')

        # Superuser can edit and delete anyone's comment
        self.client.force_authenticate(user=self.superuser)
        resp = self.client.patch(url, {'content': 'Edited by admin'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)
