contract Base {
    function make() public returns (Derived) {
        return new Derived();
    }
}

contract Derived is Base {}
