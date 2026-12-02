from django.urls import path

from apps.chat import views

urlpatterns = [
    path("applications/<int:pk>/chat/", views.ApplicationChatView.as_view()),
    path("conversations/", views.ConversationListView.as_view()),
    path("conversations/<int:pk>/messages/", views.MessageListView.as_view()),
    path("conversations/<int:pk>/read/", views.ConversationReadView.as_view()),
    path("messages/<int:pk>/attachment/", views.MessageAttachmentView.as_view()),
]
