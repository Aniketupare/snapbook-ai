"""DRF serializers for bookmarks, categories, tags, and extension captures."""

from rest_framework import serializers

from .models import Bookmark, Category, Tag
from .services.bookmark_service import (
    create_bookmark_with_ai,
    get_or_create_user_category,
    sync_bookmark_tags,
)


class CategorySerializer(serializers.ModelSerializer):
    """Serializer for user-defined bookmark categories."""

    bookmark_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ("id", "name", "slug", "color", "bookmark_count", "created_at")
        read_only_fields = ("id", "slug", "bookmark_count", "created_at")

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Category name cannot be blank.")
        return cleaned


class TagSerializer(serializers.ModelSerializer):
    """Serializer for bookmark tags."""

    class Meta:
        model = Tag
        fields = ("id", "name", "slug")
        read_only_fields = fields


class BookmarkSerializer(serializers.ModelSerializer):
    """Read/update serializer for Bookmark resources."""

    category_detail = CategorySerializer(source="category", read_only=True)
    tags = TagSerializer(many=True, read_only=True)
    category_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    tag_names = serializers.ListField(
        child=serializers.CharField(max_length=50),
        write_only=True,
        required=False,
    )

    class Meta:
        model = Bookmark
        fields = (
            "id",
            "url",
            "title",
            "summary",
            "extracted_content",
            "platform",
            "source",
            "category",
            "category_detail",
            "category_name",
            "tags",
            "tag_names",
            "is_favorite",
            "ai_processed",
            "ai_error",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "ai_processed", "ai_error", "created_at", "updated_at")

    def validate_category(self, value):
        request = self.context.get("request")
        if value is not None and request and value.user_id != request.user.id:
            raise serializers.ValidationError("You cannot assign another user's category.")
        return value

    def update(self, instance: Bookmark, validated_data):
        category_name = validated_data.pop("category_name", None)
        tag_names = validated_data.pop("tag_names", None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        if category_name is not None:
            instance.category = (
                get_or_create_user_category(instance.user, category_name)
                if category_name.strip()
                else None
            )

        instance.save()

        if tag_names is not None:
            sync_bookmark_tags(instance, tag_names)

        instance.refresh_search_vector()
        return instance


class BookmarkCreateSerializer(serializers.Serializer):
    """Validates POST /api/bookmarks/ payloads and triggers extraction + Gemini AI."""

    url = serializers.URLField(required=False, allow_blank=True, max_length=2048)
    title = serializers.CharField(required=False, allow_blank=True, max_length=300)
    summary = serializers.CharField(required=False, allow_blank=True)
    extracted_content = serializers.CharField(required=False, allow_blank=True)
    category_name = serializers.CharField(required=False, allow_blank=True, max_length=80)
    tag_names = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        default=list,
    )
    platform = serializers.CharField(required=False, allow_blank=True, max_length=40)
    is_favorite = serializers.BooleanField(required=False, default=False)
    use_ai = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        if not any(
            [
                (attrs.get("url") or "").strip(),
                (attrs.get("title") or "").strip(),
                (attrs.get("extracted_content") or "").strip(),
                (attrs.get("summary") or "").strip(),
            ]
        ):
            raise serializers.ValidationError(
                "At least one of url, title, summary, or extracted_content is required."
            )
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        return create_bookmark_with_ai(
            user=user,
            url=validated_data.get("url", ""),
            title=validated_data.get("title", ""),
            summary=validated_data.get("summary", ""),
            extracted_content=validated_data.get("extracted_content", ""),
            category_name=validated_data.get("category_name", ""),
            tag_names=validated_data.get("tag_names", []),
            platform=validated_data.get("platform", ""),
            source=Bookmark.SOURCE_WEB,
            is_favorite=validated_data.get("is_favorite", False),
            use_ai=validated_data.get("use_ai", True),
        )


class ExtensionCaptureSerializer(serializers.Serializer):
    """Validates Chrome Extension capture requests (POST /api/bookmarks/capture/)."""

    url = serializers.URLField(max_length=2048)
    title = serializers.CharField(required=False, allow_blank=True, max_length=300)
    content = serializers.CharField(required=False, allow_blank=True)
    platform = serializers.CharField(required=False, allow_blank=True, max_length=40)
    category_name = serializers.CharField(required=False, allow_blank=True, max_length=80)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        default=list,
    )

    def create(self, validated_data):
        user = self.context["request"].user
        use_ai = validated_data.get("use_ai", True)
        return create_bookmark_with_ai(
            user=user,
            url=validated_data["url"],
            title=validated_data.get("title", ""),
            extracted_content=validated_data.get("content", ""),
            category_name=validated_data.get("category_name", ""),
            tag_names=validated_data.get("tags", []),
            platform=validated_data.get("platform", ""),
            source=Bookmark.SOURCE_EXTENSION,
            use_ai=use_ai,
        )
