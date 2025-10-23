import logging
from datetime import datetime, timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from dots.models import DotsDetails, DotsGiven, DotsLabel, DotType
from user.models import User

logger = logging.getLogger('api.business')

@shared_task(bind=True, name='check_inactive_dot_givers')
def check_inactive_dot_givers(self, business_days=4):
    """
    Check for users who haven't given dots in the specified business days
    and give them accountability dots from the system user.
    """
    logger.info(f"Starting inactive dot givers check. Looking for users inactive for {business_days} business days")
    
    try:
        # Get system user (dotbot)
        system_user = get_system_user()
        if not system_user:
            logger.error("System user (dotbot@lexaon.com) not found")
            return {"error": "System user not found"}
        
        # Find inactive users
        inactive_users = find_inactive_dot_givers(business_days)
        logger.info(f"Found {len(inactive_users)} inactive users")
        
        if not inactive_users:
            return {
                "message": "No inactive users found", 
                "users_processed": 0,
                "business_days": business_days
            }
        
        # Get accountability dot configuration
        dot_config = get_accountability_dot_config()
        if not dot_config:
            logger.error("Could not get accountability dot configuration")
            return {"error": "Dot configuration not available"}
        
        # Give accountability dots
        results = give_accountability_dots(system_user, inactive_users, dot_config)
        
        logger.info(f"Accountability task completed. Processed {results['users_processed']} users")
        return results
        
    except Exception as e:
        logger.error(f"Error in check_inactive_dot_givers task: {str(e)}", exc_info=True)
        return {"error": f"Task failed: {str(e)}"}


def get_system_user():
    """Get the system user (dotbot)"""
    try:
        return User.objects.get(email='dotbot@lexaon.com', role='system', is_active=True)
    except User.DoesNotExist:
        logger.error("System user dotbot@lexaon.com not found")
        return None


def find_inactive_dot_givers(business_days=4):
    """Find users who haven't given dots in the specified business days"""
    try:
        cutoff_date = get_business_days_ago(business_days)
        logger.info(f"Looking for users inactive since: {cutoff_date}")
        
        # Debug: Check all users and their last dot activity
        all_users = User.objects.filter(is_active=True, role__in=['team_member', 'manager'])
        logger.info(f"Total active users to check: {all_users.count()}")
        
        spam_prevention_cutoff = timezone.now() - timedelta(days=4)
        
        for u in all_users:
            last_gave_dots = DotsGiven.objects.filter(giver=u).order_by('-created_at').first()
            last_gave_time = last_gave_dots.created_at if last_gave_dots else None
            
            # Check if user received system dots recently (spam prevention)
            received_system_dots_recently = DotsGiven.objects.filter(
                receiver=u,
                giver__role='system',
                created_at__gte=spam_prevention_cutoff
            ).exists()
            
            is_inactive = (last_gave_time < cutoff_date if last_gave_time else True)
            will_be_excluded = received_system_dots_recently
            
            logger.info(
                f"User: {u.email}, Last gave: {last_gave_time}, "
                f"Inactive: {is_inactive}, Spam filter: {will_be_excluded}"
            )
        
        # Find users who haven't given dots since cutoff_date
        inactive_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        ).annotate(
            last_gave_dots=Max('dots_given_by__created_at')
        ).filter(
            Q(last_gave_dots__lt=cutoff_date) | Q(last_gave_dots__isnull=True)
        ).exclude(
            dots_received_by__giver__role='system',
            dots_received_by__created_at__gte=spam_prevention_cutoff
        ).distinct()
        
        logger.info(f"Query returned {inactive_users.count()} inactive users")
        
        return list(inactive_users)
        
    except Exception as e:
        logger.error(f"Error finding inactive users: {str(e)}")
        return []

def get_accountability_dot_config():
    """Get the dot labels and type for accountability dots"""
    try:
        # The exact label names you specified
        label_names = [
            "Held oneself accountable",
            "Maintained high standards", 
            "Lived in reality",
            "Displayed good work habits"
        ]
        
        # Get the labels (assuming they exist in your system)
        labels = DotsLabel.objects.filter(label__in=label_names)
        
        if labels.count() != 4:
            logger.error(f"Expected 4 accountability labels, found {labels.count()}")
            return None
        
        # Get loop dot type
        try:
            dot_type = DotType.objects.get(type='loop')
        except DotType.DoesNotExist:
            logger.error("Dot type 'loop' not found")
            return None
        
        return {
            'labels': labels,
            'dot_type': dot_type,
            'comment': "A pattern of not contributing dot feedback has been noted. Engaging in the dot process helps maintain shared standards and supports a culture of clarity and accountability."
        }
        
    except Exception as e:
        logger.error(f"Error getting accountability dot config: {str(e)}")
        return None


def give_accountability_dots(system_user, inactive_users, config):
    """Give accountability dots to inactive users"""
    results = {
        "users_processed": 0,
        "successful_dots": [],
        "failed_dots": [],
        "total_dots_created": 0
    }
    
    for user in inactive_users:
        try:
            with transaction.atomic():
                # Create the main dots record
                dots_given = DotsGiven.objects.create(
                    giver=system_user,
                    receiver=user,
                    comment=config['comment']
                )
                
                # Create a dots detail for each accountability label
                dots_details_created = 0
                for label in config['labels']:
                    DotsDetails.objects.create(
                        dot=dots_given,
                        label=label,
                        dot_type=config['dot_type']
                    )
                    dots_details_created += 1
                
                results["successful_dots"].append({
                    "user_id": user.id,
                    "user_email": user.email,
                    "dots_given_id": dots_given.id,
                    "details_created": dots_details_created
                })
                results["users_processed"] += 1
                results["total_dots_created"] += dots_details_created
                
                logger.info(f"Successfully gave accountability dots to {user.email}")
                
        except Exception as e:
            logger.error(f"Failed to give accountability dots to {user.email}: {str(e)}")
            results["failed_dots"].append({
                "user_id": user.id,
                "user_email": user.email,
                "error": str(e)
            })
    
    return results

def get_business_days_ago(days=4):
    """Calculate date that is X business days ago (excluding weekends)"""
    current_date = timezone.now().date()
    business_days_count = 0
    
    while business_days_count < days:
        current_date -= timedelta(days=1)
        if current_date.weekday() < 5:  # Monday=0, Friday=4
            business_days_count += 1
    
    return timezone.make_aware(datetime.combine(current_date, datetime.min.time()))