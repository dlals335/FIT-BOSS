import unittest
from unittest.mock import MagicMock, patch
import sys
import os
import json
import redis
import requests

# Add the project path to sys.path to import modules
PROJECT_PATH = r"c:\Users\SSAFY\Desktop\FIT-BOSS\깃\S14P11E102\ai_models\realtime"
sys.path.insert(0, PROJECT_PATH)

# Import the class to test
# We need to mock redis before importing realtime_exercise_runner because it initializes redis in __init__
# or we can mock it during object creation if we are careful.
# However, the script imports redis at top level.

from realtime_exercise_runner import RealtimeExerciseRunner

class TestAPICommunication(unittest.TestCase):

    @patch('realtime_exercise_runner.redis.Redis')
    @patch('realtime_exercise_runner.requests.post')
    def test_api_flows(self, mock_post, mock_redis_cls):
        # Setup Mock Redis
        mock_redis_instance = MagicMock()
        mock_redis_cls.return_value = mock_redis_instance
        
        # Setup Mock Requests
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        print("\n[Test] Initializing Runner...")
        runner = RealtimeExerciseRunner(
            exercise_type="squat",
            user_id=101,
            session_id="test_session_1",
            camera_index=0
        )
        # Mock feedback engine to avoid loading heavy ML models or camera
        runner.feedback_engine = MagicMock()
        runner.emg_predictor = MagicMock()
        runner.emg_predictor.predict.return_value = (50, 50) # Mock EMG

        # ----------------------------------------------------------------
        # 1. Test Frontend Communication (Realtime Data)
        # ----------------------------------------------------------------
        print("[Test] Verifying Frontend Realtime Data Send...")
        runner.send_to_frontend(
            left_emg=50, right_emg=60, accuracy=85, 
            rep_count=1, set_count=1
        )
        
        # Check if requests.post was called with correct URL and data
        self.assertTrue(mock_post.called)
        args, kwargs = mock_post.call_args
        url = args[0]
        data = kwargs['json']
        
        print(f"  -> Called URL: {url}")
        print(f"  -> Data: {data}")
        
        self.assertIn("/api/v1/realtime/frontend-data", url)
        self.assertEqual(data['user_id'], 101)
        self.assertEqual(data['left_emg'], 50)
        self.assertEqual(data['accuracy'], 85)
        print("[Pass] Frontend API call verified.\n")

        # ----------------------------------------------------------------
        # 2. Test Unity Communication (Redis Publish on Set Complete)
        # ----------------------------------------------------------------
        print("[Test] Verifying Unity Redis Publish (Set Complete)...")
        # Simulate data for a set
        runner.session_data.total_sets = 0  # 0 sets done so far
        
        # Call publish_to_unity manually to verify logic
        total_damage = 150
        set_count = 1
        runner.publish_to_unity(total_damage, set_count)
        
        self.assertTrue(mock_redis_instance.publish.called)
        args, kwargs = mock_redis_instance.publish.call_args
        channel = args[0]
        message_json = args[1]
        message = json.loads(message_json)
        
        print(f"  -> Published to Channel: {channel}")
        print(f"  -> Message: {message}")
        
        self.assertIn("exercise:session:101", channel)
        self.assertEqual(message['type'], 'SET_COMPLETE')
        self.assertEqual(message['total_damage'], 150)
        self.assertIsInstance(message['total_damage'], int)
        print("[Pass] Redis Publish verified.\n")

        # ----------------------------------------------------------------
        # 3. Test Backend Communication (Session End)
        # ----------------------------------------------------------------
        print("[Test] Verifying Backend Session End Send...")
        # reset mock to clear previous calls
        mock_post.reset_mock()
        mock_response.status_code = 200
        
        # Populate some session data
        runner.session_data.all_emg = [50, 60, 70]
        runner.session_data.all_accuracy = [80, 90, 100]
        runner.session_data.total_reps = 3
        runner.session_data.total_sets = 1
        runner.session_data.total_damage = 150
        
        runner.send_session_end()
        
        self.assertTrue(mock_post.called)
        args, kwargs = mock_post.call_args
        url = args[0]
        data = kwargs['json']
        
        print(f"  -> Called URL: {url}")
        print(f"  -> Data: {data}")
        
        self.assertIn("/api/v1/realtime/session/end", url)
        self.assertEqual(data['total_damage'], 150)
        self.assertAlmostEqual(data['avg_emg'], 60.0)
        self.assertAlmostEqual(data['avg_accuracy'], 90.0)
        print("[Pass] Backend Session End API call verified.\n")

if __name__ == '__main__':
    unittest.main()
