#!/usr/bin/env python3
"""
Test Product Settings Integration with Article Variants
Focused test for the specific integration flow requested
"""

import sys
sys.path.insert(0, '/app')

from backend_test import BusinessCentralAPITester

def main():
    """Run Product Settings Integration test"""
    tester = BusinessCentralAPITester()
    
    print("\n" + "="*80)
    print("🔧 PRODUCT SETTINGS INTEGRATION WITH ARTICLE VARIANTS TEST")
    print("="*80)
    
    # Step 1: Authenticate
    print("\n🔐 Step 0: Authenticating...")
    if not tester.test_user_registration_and_login():
        print("\n❌ Authentication failed. Cannot proceed with tests.")
        sys.exit(1)
    
    # Step 2: Run the integration test
    print("\n" + "="*80)
    success = tester.test_product_settings_article_integration()
    
    # Print summary
    print("\n" + "="*80)
    print("📊 TEST SUMMARY")
    print("="*80)
    print(f"Total Tests Run: {tester.tests_run}")
    print(f"Tests Passed: {tester.tests_passed}")
    print(f"Tests Failed: {tester.tests_run - tester.tests_passed}")
    print(f"Success Rate: {(tester.tests_passed / tester.tests_run * 100):.1f}%")
    print("="*80)
    
    if success and tester.tests_passed == tester.tests_run:
        print("\n✅ ALL TESTS PASSED - Product Settings Integration Working Perfectly!")
        sys.exit(0)
    else:
        print("\n❌ SOME TESTS FAILED - Please review the output above")
        sys.exit(1)

if __name__ == "__main__":
    main()
