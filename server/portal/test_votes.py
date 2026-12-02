from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .tests import verified_client
from .request_models import ContentRequest, RequestVote, RequestEvent, RequestNote
from .catalog_models import CatalogItem


class VoteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.a=User.objects.create_user('owner_private_name')
        cls.b=User.objects.create_user('voter_private_name')
        cls.c=User.objects.create_user('outsider_name')
        cls.admin=User.objects.create_superuser('admin_votes',password='Long!Admin-Votes-56')

    def setUp(self):
        self.client.force_login(self.a)
        self.bclient=Client();self.bclient.force_login(self.b)
        self.cclient=Client();self.cclient.force_login(self.c)
        self.aclient=Client();verified_client(self.aclient,self.admin)
        self.item=self.make_item('Film test')

    def make_item(self,title,**extra):
        data=dict(creator=self.a,category='films',kind='movie',title=title,normalized_title=title.lower(),year=2025,private_comment='OWNER_SECRET_77',original_title='PRIVATE_ALIAS_77')
        data.update(extra)
        item=ContentRequest.objects.create(**data)
        RequestVote.objects.create(request=item,user=item.creator)
        RequestEvent.objects.create(request=item,actor=item.creator,status=item.status)
        return item

    def vote(self,client,action='join',item=None):
        return client.post(reverse('request_vote',args=[(item or self.item).pk]),{'action':action})

    def admin_action(self,action,item=None,**kwargs):
        return self.aclient.post(reverse('request_admin_action',args=[(item or self.item).pk]),dict(action=action,**kwargs))

    def test_creator_vote_on_reviewed_creation(self):
        url=reverse('create_request'); data=dict(category='films',kind='movie',title='Film absent unique',year=2025)
        review=self.client.post(url,dict(data,action='check')).context['review']
        self.assertRedirects(self.client.post(url,dict(data,action='create',review=review)),reverse('my_requests'))
        item=ContentRequest.objects.get(title=data['title'])
        self.assertEqual(item.votes.get().user_id,self.a.pk)
        self.assertTrue(item.votes.get().active)

    def test_join_idempotent_and_unique_constraint(self):
        for _ in range(2): self.vote(self.bclient);self.vote(self.client)
        self.assertEqual(self.item.votes.filter(active=True).count(),2)
        with self.assertRaises(IntegrityError),transaction.atomic(): RequestVote.objects.create(request=self.item,user=self.b)
        self.item.refresh_from_db();self.assertEqual(self.item.status,'pending')

    def test_creator_withdraw_does_not_cancel_others(self):
        self.vote(self.bclient)
        self.client.post(reverse('cancel_request',args=[self.item.pk]),{'confirm':'1'})
        self.item.refresh_from_db();self.assertEqual(self.item.status,'pending')
        self.assertEqual(self.item.votes.filter(active=True).count(),1)
        self.assertContains(self.bclient.get(reverse('my_requests')),self.item.title)
        self.assertContains(self.client.get(reverse('my_requests')),self.item.title)

    def test_last_interest_cancels_and_history_kept(self):
        self.vote(self.bclient);self.vote(self.client,'withdraw');self.vote(self.bclient,'withdraw')
        self.item.refresh_from_db();self.assertEqual(self.item.status,'cancelled')
        self.assertEqual(self.item.events.count(),2)
        self.assertEqual(self.item.votes.count(),2)
        self.assertNotContains(self.cclient.get(reverse('community_requests')),self.item.title)
        self.assertContains(self.bclient.get(reverse('my_requests')),self.item.title)
        self.vote(self.cclient);self.assertFalse(self.item.votes.filter(user=self.c).exists())

    def test_rejoin_reuses_membership(self):
        self.vote(self.bclient);self.vote(self.bclient,'withdraw');self.vote(self.bclient)
        self.assertEqual(self.item.votes.filter(user=self.b).count(),1)
        self.assertTrue(self.item.votes.get(user=self.b).active)

    def test_privacy_for_joined_and_public_detail(self):
        self.vote(self.bclient)
        for client,url in [(self.bclient,'my_request_detail'),(self.cclient,'community_request_detail'),(self.client,'community_request_detail')]:
            r=client.get(reverse(url,args=[self.item.pk]));self.assertEqual(r.status_code,200)
            for text in ['OWNER_SECRET_77','PRIVATE_ALIAS_77','owner_private_name','voter_private_name','admin_votes']:
                # V1.2: only the viewer's own name may appear in the navigation.
                viewer = self.b.username if client is self.bclient else self.c.username if client is self.cclient else self.a.username
                if text == viewer:
                    self.assertNotIn(text,r.content.decode().split('<main id="content"',1)[1])
                else:
                    self.assertNotContains(r,text)
        r=self.aclient.get(reverse('request_admin_detail',args=[self.item.pk]))
        for text in ['OWNER_SECRET_77','owner_private_name','voter_private_name']:self.assertContains(r,text)
        self.assertEqual(self.cclient.get(reverse('my_request_detail',args=[self.item.pk])).status_code,404)

    def test_status_permissions_and_history(self):
        url=reverse('request_admin_action',args=[self.item.pk])
        self.assertEqual(self.bclient.post(url,{'action':'status','status':'accepted'}).status_code,403)
        self.assertEqual(self.aclient.get(url).status_code,405)
        for status in ['accepted','processing','available','refused','cancelled']:
            self.assertEqual(self.admin_action('status',status=status).status_code,302)
            self.item.refresh_from_db();self.assertEqual(self.item.status,status)
        self.assertEqual(self.item.events.count(),6)
        self.assertEqual(self.item.events.first().actor_id,self.admin.pk)

    def test_comments_scope_and_recipient_validation(self):
        self.vote(self.bclient)
        for scope,text,recipient in [('public','PUBLIC_77',''),('private','PRIVATE_B_77',self.b.pk),('admin','ADMIN_77','')]:
            self.assertEqual(self.admin_action('note',scope=scope,text=text,recipient=recipient).status_code,302)
        self.assertEqual(self.admin_action('note',scope='private',text='INVALID_77',recipient=self.c.pk).status_code,400)
        for client,url,visible,hidden in [(self.bclient,'my_request_detail',['PUBLIC_77','PRIVATE_B_77'],['ADMIN_77','OWNER_SECRET_77']),(self.client,'my_request_detail',['PUBLIC_77','OWNER_SECRET_77'],['PRIVATE_B_77','ADMIN_77']),(self.cclient,'community_request_detail',['PUBLIC_77'],['PRIVATE_B_77','ADMIN_77','OWNER_SECRET_77']),(self.aclient,'request_admin_detail',['PUBLIC_77','PRIVATE_B_77','ADMIN_77','OWNER_SECRET_77'],['INVALID_77'])]:
            r=client.get(reverse(url,args=[self.item.pk]))
            for text in visible:self.assertContains(r,text)
            for text in hidden:self.assertNotContains(r,text)

    def test_popularity_sort_and_accepted_duplicate(self):
        other=self.make_item('Second film')
        self.vote(self.bclient);self.admin_action('status',status='accepted')
        page=self.cclient.get(reverse('community_requests'),{'sort':'popular'}).context['page']
        self.assertEqual([r.pk for r in page],[self.item.pk,other.pk])
        r=self.cclient.post(reverse('create_request'),dict(category='films',kind='movie',title=self.item.title,year=2025,action='check'))
        self.assertTrue(r.context['duplicate_block'])
        self.assertContains(r,reverse('community_request_detail',args=[self.item.pk]))

    def test_manual_catalog_link(self):
        movie=CatalogItem.objects.create(plex_key='200',section_key='1',category='films',kind='movie',title='Film test',sort_title='film test',year=2025,first_seen=timezone.now(),last_seen=timezone.now())
        self.assertEqual(self.admin_action('status',status='available',catalog_id=movie.pk+100).status_code,400)
        self.assertEqual(self.admin_action('status',status='available',catalog_id=movie.pk).status_code,302)
        self.item.refresh_from_db();self.assertEqual(self.item.linked_catalog_id,movie.pk);self.assertIsNotNone(self.item.available_at)
        self.assertContains(self.client.get(reverse('my_request_detail',args=[self.item.pk])),reverse('catalog_detail',args=[movie.pk]))
        self.admin_action('status',status='processing');self.item.refresh_from_db();self.assertIsNone(self.item.linked_catalog_id)

    def test_merge_deduplicates_votes_and_keeps_private_source(self):
        target=self.make_item('Autre titre',creator=self.b)
        self.vote(self.bclient);self.vote(self.cclient)
        self.assertEqual(self.admin_action('merge',target_id=target.pk,confirm='1').status_code,302)
        self.item.refresh_from_db();self.assertEqual(self.item.merged_into_id,target.pk);self.assertEqual(self.item.status,'cancelled')
        self.assertEqual(target.votes.filter(active=True).count(),3)
        self.assertEqual(self.item.votes.count(),3)
        self.assertNotContains(self.bclient.get(reverse('my_request_detail',args=[self.item.pk])),'OWNER_SECRET_77')
        self.assertContains(self.client.get(reverse('my_request_detail',args=[self.item.pk])),'OWNER_SECRET_77')
        self.assertEqual(self.admin_action('status',status='pending').status_code,400)

    def test_correct_title_and_reject_duplicate(self):
        target=self.make_item('Autre film')
        self.assertEqual(self.admin_action('correct',title=target.title,year=2025).status_code,400)
        self.assertEqual(self.admin_action('correct',title='Titre corrigé',year=2024).status_code,302)
        self.item.refresh_from_db();self.assertEqual(self.item.normalized_title,'titre corrige')
        self.assertEqual(self.item.year,2024)

    def test_csrf_and_get_no_mutation(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.b)
        url=reverse('request_vote',args=[self.item.pk])
        self.assertEqual(c.post(url,{'action':'join'}).status_code,403)
        self.assertEqual(self.bclient.get(url).status_code,405)
        self.assertEqual(self.item.votes.count(),1)

    def test_disabled_account_interest_retained(self):
        self.vote(self.bclient)
        self.b.is_active=False;self.b.save(update_fields=['is_active'])
        self.assertEqual(self.item.votes.filter(active=True).count(),2)
        self.assertContains(self.aclient.get(reverse('request_admin_detail',args=[self.item.pk])),'compte désactivé')
